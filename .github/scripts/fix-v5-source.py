#!/usr/bin/env python3
"""Apply RealmeBudsGlass V5 build, battery parser, transport and black/gold UI fixes."""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: fix-v5-source.py <extracted-project-directory>")
root = Path(sys.argv[1])
java = root / "app/src/main/java/com/realme/budsglass"

def read(rel):
    p = java / rel
    if not p.is_file():
        raise SystemExit(f"Missing expected source file: {p}")
    return p, p.read_text(encoding="utf-8")

def write(p, text):
    p.write_text(text, encoding="utf-8")

def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label} anchor, found {count}")
    return text.replace(old, new, 1)

# --- Previous compile fixes ---
p, text = read("ui/components/AutomationCard.kt")
anchor = "import androidx.compose.material3.SwitchDefaults\n"
missing = [
    "import androidx.compose.material3.Slider\n",
    "import androidx.compose.material3.SliderDefaults\n",
]
if any(item not in text for item in missing):
    text = replace_once(text, anchor, anchor + "".join(x for x in missing if x not in text), "Slider imports")
write(p, text)

p, text = read("ui/glass/GyroscopeSensor.kt")
old = """        if (gravity != null) {
            manager.registerListener(listener, gravity, SensorManager.SENSOR_DELAY_UI)
        }"""
new = """        if (manager != null && gravity != null) {
            manager.registerListener(listener, gravity, SensorManager.SENSOR_DELAY_UI)
        }"""
if old in text:
    text = text.replace(old, new, 1)
elif new not in text:
    raise SystemExit("Could not find nullable SensorManager block")
write(p, text)

# --- Battery parser: isolate unknown values per component. ---
p, text = read("data/BudsBatteryDiagnostic.kt")
marker = "    private data class ParsedTriBattery(\n"
helper = """    /** Decode one battery byte as unsigned: bit 7 = charging, bits 0..6 = level. */
    private fun decodeBatteryValue(raw: Byte): Pair<Int, Boolean>? {
        val unsigned = raw.toInt() and 0xFF
        val level = unsigned and 0x7F
        // 0x7F (and therefore 0xFF) is the protocol's unknown-level sentinel.
        if (level == 0x7F || level !in 0..100) return null
        return level to ((unsigned and 0x80) != 0)
    }

"""
if "private fun decodeBatteryValue(raw: Byte)" not in text:
    text = replace_once(text, marker, helper + marker, "battery decoder insertion")

old_loop = """                var valid = true

                for (p in 0 until count) {
                    val part = data[pairsStart + p * 2].toInt() and 0xFF
                    val rawVal = data[pairsStart + p * 2 + 1].toInt() and 0xFF
                    val pct = rawVal and 0x7F
                    val chg = (rawVal and 0x80) != 0
                    if (part !in 1..3 || pct !in 0..100) {
                        valid = false
                        break
                    }
                    when (part) {
                        1 -> { left = pct; leftChg = chg }
                        2 -> { right = pct; rightChg = chg }
                        3 -> { caseBat = pct; caseChg = chg }
                    }
                }
                if (valid && (left >= 0 || right >= 0 || caseBat >= 0)) {
                    return ParsedTriBattery(left, right, caseBat, leftChg, rightChg, caseChg)
                }"""
new_loop = """                for (p in 0 until count) {
                    val part = data[pairsStart + p * 2].toInt() and 0xFF
                    if (part !in 1..3) continue
                    val decoded = decodeBatteryValue(data[pairsStart + p * 2 + 1]) ?: continue
                    val pct = decoded.first
                    val chg = decoded.second
                    when (part) {
                        1 -> { left = pct; leftChg = chg }
                        2 -> { right = pct; rightChg = chg }
                        3 -> { caseBat = pct; caseChg = chg }
                    }
                }
                // An unknown component must not invalidate the other valid component readings.
                if (left >= 0 || right >= 0 || caseBat >= 0) {
                    return ParsedTriBattery(left, right, caseBat, leftChg, rightChg, caseChg)
                }"""
text = replace_once(text, old_loop, new_loop, "0x8106 battery loop")

# The phone reported this Fast Pair Message Stream endpoint in the SDP UUID list.
text = replace_once(
    text,
    "    private val FAST_PAIR_UUID: ParcelUuid =\n        ParcelUuid.fromString(\"0000FE2C-0000-1000-8000-00805F9B34FB\")\n",
    "    private val FAST_PAIR_UUID: ParcelUuid =\n        ParcelUuid.fromString(\"0000FE2C-0000-1000-8000-00805F9B34FB\")\n    private val FAST_PAIR_MESSAGE_STREAM_UUID =\n        UUID.fromString(\"DF21FE2C-2515-4FDB-8886-F12C4D67927C\")\n",
    "Fast Pair Message Stream UUID"
)

metadata_anchor = "    private fun readMetadataInt(device: BluetoothDevice, key: Int): Int? {\n"
fp_parser = """    /** Parse Fast Pair Message Stream group 0x03 / code 0x03 battery update frames. */
    private fun parseFastPairBatteryUpdates(data: ByteArray): ParsedTriBattery? {
        var offset = 0
        var latest: ParsedTriBattery? = null
        while (offset + 4 <= data.size) {
            val group = data[offset].toInt() and 0xFF
            val code = data[offset + 1].toInt() and 0xFF
            val length = ((data[offset + 2].toInt() and 0xFF) shl 8) or
                (data[offset + 3].toInt() and 0xFF)
            if (offset + 4 + length > data.size) break
            if (group == 0x03 && code == 0x03 && length == 3) {
                val left = decodeBatteryValue(data[offset + 4])
                val right = decodeBatteryValue(data[offset + 5])
                val caseValue = decodeBatteryValue(data[offset + 6])
                if (left != null || right != null || caseValue != null) {
                    latest = ParsedTriBattery(
                        left = left?.first ?: -1,
                        right = right?.first ?: -1,
                        caseBat = caseValue?.first ?: -1,
                        leftCharging = left?.second ?: false,
                        rightCharging = right?.second ?: false,
                        caseCharging = caseValue?.second ?: false
                    )
                }
            }
            offset += 4 + length
        }
        return latest
    }

"""
if "private fun parseFastPairBatteryUpdates" not in text:
    text = replace_once(text, metadata_anchor, fp_parser + metadata_anchor, "Fast Pair parser insertion")

# Connect to the dedicated Fast Pair RFCOMM stream when SDP confirmed it.
rfcomm_end = """                    }
                }
                sb.appendLine()

                // 5. BLE 广播快扫（4 秒），显式捕获 0xA408 / 0x08A4 与 Fast Pair (FE2C)"""
fp_attempt = """                    }

                    if (discoveredUuids.any { it.equals(FAST_PAIR_MESSAGE_STREAM_UUID.toString(), ignoreCase = true) } &&
                        (foundLeft < 0 || foundRight < 0 || foundCase < 0)) {
                        sb.appendLine("  尝试 Fast Pair Message Stream (DF21FE2C...) ...")
                        val fpSocket = runCatching {
                            device.createRfcommSocketToServiceRecord(FAST_PAIR_MESSAGE_STREAM_UUID)
                        }.getOrNull()
                        if (fpSocket == null) {
                            sb.appendLine("    ✗ 无法创建 Fast Pair RFCOMM Socket")
                        } else if (!connectWithTimeout(fpSocket, 4500L)) {
                            sb.appendLine("    ✗ Fast Pair Message Stream 连接失败或超时")
                            runCatching { fpSocket.close() }
                        } else {
                            val received = java.io.ByteArrayOutputStream()
                            val readFailure = java.util.concurrent.atomic.AtomicReference<String?>(null)
                            val readDone = CountDownLatch(1)
                            val input = fpSocket.inputStream
                            val reader = thread(name = "fast-pair-stream-reader", isDaemon = true) {
                                try {
                                    val buffer = ByteArray(512)
                                    while (true) {
                                        val count = input.read(buffer)
                                        if (count < 0) break
                                        if (count > 0) received.write(buffer, 0, count)
                                    }
                                } catch (e: Exception) {
                                    readFailure.set(e.message ?: e.javaClass.simpleName)
                                } finally {
                                    readDone.countDown()
                                }
                            }

                            try {
                                sb.appendLine("    ✓ Fast Pair Message Stream 已连接")
                                // Spec-defined request: Device Information / Active Components Request.
                                val activeRequest = byteArrayOf(0x03, 0x05, 0x00, 0x00)
                                runCatching {
                                    fpSocket.outputStream.write(activeRequest)
                                    fpSocket.outputStream.flush()
                                }.onSuccess {
                                    sb.appendLine("    → 已发送规范请求 03 05 00 00（活动组件状态）")
                                }.onFailure {
                                    sb.appendLine("    ✗ 活动组件请求发送失败: " + (it.message ?: it.javaClass.simpleName))
                                }

                                val finished = readDone.await(8, TimeUnit.SECONDS)
                                if (!finished) sb.appendLine("    (读取窗口结束，主动关闭 Socket 以解除阻塞读取)")
                            } catch (e: Exception) {
                                sb.appendLine("    ✗ Fast Pair 读取过程异常: " + (e.message ?: e.javaClass.simpleName))
                            } finally {
                                runCatching { fpSocket.close() }
                                readDone.await(1, TimeUnit.SECONDS)
                                runCatching { reader.join(1000L) }
                            }

                            val streamBytes = received.toByteArray()
                            sb.appendLine("    Fast Pair 原始接收字节数: " + streamBytes.size)
                            if (streamBytes.isNotEmpty()) {
                                sb.appendLine("    ← 原始数据: " + streamBytes.toHexString())
                                var frameOffset = 0
                                var frameCount = 0
                                while (frameOffset + 4 <= streamBytes.size) {
                                    val group = streamBytes[frameOffset].toInt() and 0xFF
                                    val code = streamBytes[frameOffset + 1].toInt() and 0xFF
                                    val length = ((streamBytes[frameOffset + 2].toInt() and 0xFF) shl 8) or
                                        (streamBytes[frameOffset + 3].toInt() and 0xFF)
                                    if (frameOffset + 4 + length > streamBytes.size) {
                                        sb.appendLine("    未完整帧: group=0x%02X code=0x%02X 声明长度=%d 剩余=%d".format(
                                            group, code, length, streamBytes.size - frameOffset - 4
                                        ))
                                        break
                                    }
                                    val payload = streamBytes.copyOfRange(frameOffset + 4, frameOffset + 4 + length)
                                    sb.appendLine("    Fast Pair 帧 #%d: group=0x%02X code=0x%02X len=%d payload=%s".format(
                                        frameCount + 1, group, code, length, payload.toHexString()
                                    ))
                                    frameCount++
                                    frameOffset += 4 + length
                                }
                                if (frameOffset < streamBytes.size && frameOffset + 4 > streamBytes.size) {
                                    sb.appendLine("    帧尾残留字节: " + streamBytes.copyOfRange(frameOffset, streamBytes.size).toHexString())
                                }

                                val parsed = parseFastPairBatteryUpdates(streamBytes)
                                if (parsed != null) {
                                    if (parsed.left in 0..100) { foundLeft = parsed.left; leftCharging = parsed.leftCharging }
                                    if (parsed.right in 0..100) { foundRight = parsed.right; rightCharging = parsed.rightCharging }
                                    if (parsed.caseBat in 0..100) { foundCase = parsed.caseBat; caseCharging = parsed.caseCharging }
                                    if (!sources.contains("Fast Pair Message Stream")) sources += "Fast Pair Message Stream"
                                    sb.appendLine("    ✓ 已解析三路电量：L=" + parsed.left + " R=" + parsed.right + " 盒=" + parsed.caseBat)
                                } else {
                                    sb.appendLine("    (收到数据，但没有匹配 03 03 00 03 电量通知帧)")
                                }
                            } else {
                                sb.appendLine("    (连接成功但没有收到任何应用层字节；这与“收到但解析失败”不同)")
                                readFailure.get()?.let { sb.appendLine("    读取结束原因: " + it) }
                            }
                        }
                    }
                }
                sb.appendLine()

                // 5. BLE 广播扫描（10 秒），显式捕获 0xA408 / 0x08A4 与 Fast Pair (FE2C)"""
text = replace_once(text, rfcomm_end, fp_attempt, "Fast Pair RFCOMM attempt insertion")
text = text.replace("[5] BLE 广播快扫 (4.0s · 含 0xA408 厂商数据识别)", "[5] BLE 广播扫描 (10.0s · 含 0xA408 厂商数据识别)")
text = text.replace("latch.await(4, TimeUnit.SECONDS)", "latch.await(10, TimeUnit.SECONDS)")
text = text.replace("latch.await(4000L, TimeUnit.MILLISECONDS)", "latch.await(10000L, TimeUnit.MILLISECONDS)")
# Capture raw BLE advertisements too: Fast Pair devices may rotate their BLE address.
ble_declare = """                        val bleHits = CopyOnWriteArrayList<String>()
                        val seenKeys = mutableSetOf<String>()"""
ble_declare_new = """                        val bleHits = CopyOnWriteArrayList<String>()
                        val rawBlePackets = CopyOnWriteArrayList<String>()
                        val seenKeys = mutableSetOf<String>()"""
if "val rawBlePackets" not in text:
    text = replace_once(text, ble_declare, ble_declare_new, "BLE raw packet list")

ble_address = """                                val addr = rDev.address ?: ""
                                val mfg = record?.manufacturerSpecificData"""
ble_address_new = """                                val addr = rDev.address ?: ""
                                if (rawBlePackets.size < 24) {
                                    val raw = record?.bytes?.toHexString().orEmpty()
                                    val advertisedUuids = record?.serviceUuids?.joinToString(",") { it.uuid.toString() }.orEmpty()
                                    if (raw.isNotBlank()) {
                                        rawBlePackets.add("  • RAW [" + addr + "] RSSI=" + result.rssi +
                                            " name=" + rName.ifBlank { "-" } + " uuids=" +
                                            advertisedUuids.ifBlank { "-" } + " bytes=" + raw)
                                    }
                                }
                                val mfg = record?.manufacturerSpecificData"""
if "rawBlePackets.add(" not in text:
    text = replace_once(text, ble_address, ble_address_new, "BLE raw packet capture")

ble_output = """                            } else {
                                bleHits.forEach { sb.appendLine(it) }
                            }
                        } else {
                            sb.appendLine("  启动 BLE 扫描失败。")"""
ble_output_new = """                            } else {
                                bleHits.forEach { sb.appendLine(it) }
                            }
                            if (rawBlePackets.isNotEmpty()) {
                                sb.appendLine("  [原始 BLE 广播样本 " + rawBlePackets.size + " 条；用于识别随机地址/未命名广播]")
                                rawBlePackets.forEach { sb.appendLine(it) }
                            } else {
                                sb.appendLine("  [扫描窗口内未取得可解析的原始 BLE 广播包]")
                            }
                        } else {
                            sb.appendLine("  启动 BLE 扫描失败。")"""
if "原始 BLE 广播样本" not in text:
    text = replace_once(text, ble_output, ble_output_new, "BLE raw packet output")

write(p, text)

# --- Screenshot-inspired matte charcoal / gold home page. ---
p, text = read("MainActivity.kt")
old_backdrop = """        AuroraLiquidBackdrop(
            tilt = tilt,
            intensity = settings.glassIntensity,
            preset = preset,
            shimmerEnabled = settings.liquidShimmerEnabled
        )"""
new_backdrop = """        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(
                    Brush.verticalGradient(
                        listOf(Color(0xFF171716), Color(0xFF0B0B0A), Color(0xFF15120E))
                    )
                )
        )"""
text = replace_once(text, old_backdrop, new_backdrop, "charcoal background replacement")
text = text.replace("import com.realme.budsglass.ui.glass.AuroraLiquidBackdrop\n", "")

start = text.index("@Composable\nprivate fun DevicePage(")
end = text.index("@Composable\nprivate fun AutomationPage(", start)
new_device_ui = r'''private val CarbonGold = Color(0xFFFFC928)
private val CarbonPanel = Color(0xFF242423)
private val CarbonPanelDeep = Color(0xFF191918)
private val CarbonText = Color(0xFFF6F4EE)
private val CarbonMuted = Color(0xFFB5B3AD)

@Composable
private fun MatteGoldCard(
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit
) {
    val shape = RoundedCornerShape(25.dp)
    Box(
        modifier = modifier
            .clip(shape)
            .background(Brush.verticalGradient(listOf(CarbonPanel, CarbonPanelDeep)))
            .border(1.dp, CarbonGold.copy(alpha = 0.43f), shape)
    ) { content() }
}

@Composable
private fun DevicePage(
    status: BudsStatus,
    settings: AppSettings,
    tilt: Offset,
    preset: GlassPreset,
    onRefresh: () -> Unit,
    onOpenBluetooth: () -> Unit,
    onOpenEarbudsSettings: () -> Unit,
    onPushFluidCloud: () -> Unit,
    onPreviewPopup: () -> Unit,
    onRunDiagnostic: () -> Unit
) {
    Column(modifier = Modifier.padding(start = 3.dp, top = 3.dp, bottom = 1.dp)) {
        Text("REALME BUDS  /  T200 LITE", color = CarbonMuted, fontSize = 10.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.45.sp)
        Spacer(Modifier.height(5.dp))
        Text("设备", color = CarbonText, fontSize = 30.sp, fontWeight = FontWeight.Bold)
        Text("设备状态与三路独立电量", color = CarbonMuted, fontSize = 12.sp)
    }

    DeviceHeroPanel(status = status, onRefresh = onRefresh)
    BatteryRingsPanel(status = status, onRunDiagnostic = onRunDiagnostic)
    NoiseControlPanel(onOpenEarbudsSettings = onOpenEarbudsSettings)
    DeviceShortcutTiles(
        onOpenEarbudsSettings = onOpenEarbudsSettings,
        onOpenBluetooth = onOpenBluetooth
    )
    Text(
        text = "数据来源：${status.batterySource}  ·  未读取到的数值始终显示 --",
        color = CarbonMuted,
        fontSize = 10.5.sp,
        modifier = Modifier.padding(horizontal = 4.dp, vertical = 2.dp)
    )
}

@Composable
private fun DeviceHeroPanel(status: BudsStatus, onRefresh: () -> Unit) {
    MatteGoldCard(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(horizontal = 18.dp, vertical = 15.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .clip(RoundedCornerShape(50))
                        .background(Color.White.copy(alpha = 0.075f))
                        .border(1.dp, Color.White.copy(alpha = 0.10f), RoundedCornerShape(50))
                        .padding(horizontal = 12.dp, vertical = 8.dp)
                ) {
                    Box(Modifier.size(7.dp).clip(CircleShape).background(if (status.isConnected) Color(0xFF36D58B) else Color(0xFFFF6577)))
                    Spacer(Modifier.width(7.dp))
                    Text(
                        text = if (status.isConnected) "已连接" else if (status.isPaired) "已配对 · 未连接" else "等待连接",
                        color = CarbonText,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                }
                Box(
                    modifier = Modifier
                        .size(38.dp)
                        .clip(CircleShape)
                        .background(Color.White.copy(alpha = 0.07f))
                        .clickable(onClick = onRefresh),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "刷新", tint = CarbonText, modifier = Modifier.size(19.dp))
                }
            }
            Spacer(Modifier.height(3.dp))
            BudsProductIllustration()
            Text(status.deviceName.ifBlank { "realme Buds T200 Lite" }, color = CarbonText, fontSize = 21.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(3.dp))
            Text(status.statusMessage, color = CarbonMuted, fontSize = 12.sp, lineHeight = 17.sp)
        }
    }
}

@Composable
private fun BudsProductIllustration() {
    Canvas(
        modifier = Modifier
            .fillMaxWidth()
            .height(182.dp)
            .padding(horizontal = 5.dp)
    ) {
        val cx = size.width / 2f
        val cy = size.height / 2f
        drawCircle(
            brush = Brush.radialGradient(
                listOf(CarbonGold.copy(alpha = 0.14f), Color.Transparent),
                center = Offset(cx, cy + 14.dp.toPx()),
                radius = 125.dp.toPx()
            ),
            center = Offset(cx, cy + 14.dp.toPx()),
            radius = 125.dp.toPx()
        )
        val caseWidth = 194.dp.toPx()
        val caseHeight = 64.dp.toPx()
        val caseLeft = cx - caseWidth / 2f
        val caseTop = cy + 20.dp.toPx()
        drawRoundRect(
            brush = Brush.verticalGradient(listOf(Color(0xFFF5F5F2), Color(0xFFC9C9C5), Color(0xFF858580)), caseTop, caseTop + caseHeight),
            topLeft = Offset(caseLeft, caseTop),
            size = Size(caseWidth, caseHeight),
            cornerRadius = CornerRadius(29.dp.toPx(), 29.dp.toPx())
        )
        drawRoundRect(
            color = Color.White.copy(alpha = 0.55f),
            topLeft = Offset(caseLeft + 1.dp.toPx(), caseTop + 1.dp.toPx()),
            size = Size(caseWidth - 2.dp.toPx(), caseHeight - 2.dp.toPx()),
            cornerRadius = CornerRadius(29.dp.toPx(), 29.dp.toPx()),
            style = Stroke(width = 1.dp.toPx())
        )
        drawRoundRect(
            brush = Brush.horizontalGradient(listOf(Color(0xFF777773), Color(0xFFE8E8E4), Color(0xFF777773))),
            topLeft = Offset(caseLeft + 8.dp.toPx(), caseTop - 7.dp.toPx()),
            size = Size(caseWidth - 16.dp.toPx(), 15.dp.toPx()),
            cornerRadius = CornerRadius(8.dp.toPx(), 8.dp.toPx())
        )
        drawCircle(color = CarbonGold, radius = 2.4.dp.toPx(), center = Offset(cx, caseTop + 40.dp.toPx()))
        fun drawBud(x: Float, y: Float, flip: Float) {
            val head = Offset(x, y)
            drawCircle(Color(0xFFE9E9E6), 16.dp.toPx(), head)
            drawCircle(Color.White.copy(alpha = 0.9f), 10.dp.toPx(), Offset(x - 4.dp.toPx() * flip, y - 3.dp.toPx()))
            drawRoundRect(
                brush = Brush.verticalGradient(listOf(Color.White, Color(0xFFB8B8B4))),
                topLeft = Offset(x - 6.dp.toPx(), y + 6.dp.toPx()),
                size = Size(12.dp.toPx(), 48.dp.toPx()),
                cornerRadius = CornerRadius(6.dp.toPx(), 6.dp.toPx())
            )
            drawRoundRect(
                color = Color.White.copy(alpha = 0.65f),
                topLeft = Offset(x - 6.dp.toPx(), y + 6.dp.toPx()),
                size = Size(12.dp.toPx(), 48.dp.toPx()),
                cornerRadius = CornerRadius(6.dp.toPx(), 6.dp.toPx()),
                style = Stroke(0.8.dp.toPx())
            )
        }
        drawBud(cx - 49.dp.toPx(), cy - 49.dp.toPx(), -1f)
        drawBud(cx + 49.dp.toPx(), cy - 65.dp.toPx(), 1f)
    }
}

@Composable
private fun BatteryRingsPanel(status: BudsStatus, onRunDiagnostic: () -> Unit) {
    MatteGoldCard(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(horizontal = 15.dp, vertical = 16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text("电量状态", color = CarbonText, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(30.dp))
                        .background(CarbonGold.copy(alpha = 0.11f))
                        .clickable(enabled = !status.isDiagnosticRunning, onClick = onRunDiagnostic)
                        .padding(horizontal = 10.dp, vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (status.isDiagnosticRunning) {
                        CircularProgressIndicator(color = CarbonGold, strokeWidth = 2.dp, modifier = Modifier.size(13.dp))
                    } else {
                        Icon(Icons.Rounded.BugReport, contentDescription = null, tint = CarbonGold, modifier = Modifier.size(14.dp))
                    }
                    Spacer(Modifier.width(5.dp))
                    Text("诊断", color = CarbonGold, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                }
            }
            Spacer(Modifier.height(17.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically
            ) {
                BatteryRingItem("左耳", status.leftBatteryPercent, status.leftCharging)
                BatteryRingItem("右耳", status.rightBatteryPercent, status.rightCharging)
                BatteryRingItem("充电盒", status.caseBatteryPercent, status.caseCharging)
            }
            Spacer(Modifier.height(13.dp))
            Text(
                text = when {
                    status.isConnected && status.lastDiagnosticEpochMs > 0L -> "已连接 · 最近读取 ${formatTime(status.lastDiagnosticEpochMs)}"
                    status.isConnected -> "已连接 · 等待三路独立电量数据"
                    listOf(status.leftBatteryPercent, status.rightBatteryPercent, status.caseBatteryPercent).any { it in 0..100 } -> "非实时 · 以下为上次成功读取的数据"
                    else -> "暂不可获取 · 请连接耳机并打开充电盒盖后诊断"
                },
                color = CarbonMuted,
                fontSize = 10.5.sp
            )
        }
    }
}

@Composable
private fun BatteryRingItem(label: String, percent: Int, charging: Boolean) {
    val valid = percent in 0..100
    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(94.dp)) {
        Box(contentAlignment = Alignment.Center, modifier = Modifier.size(78.dp)) {
            Canvas(Modifier.fillMaxSize()) {
                val stroke = 6.dp.toPx()
                val inset = stroke / 2f + 1.dp.toPx()
                val arcSize = Size(size.width - inset * 2f, size.height - inset * 2f)
                drawArc(
                    color = Color.White.copy(alpha = 0.13f), startAngle = -90f, sweepAngle = 360f,
                    useCenter = false, topLeft = Offset(inset, inset), size = arcSize,
                    style = Stroke(width = stroke, cap = StrokeCap.Round)
                )
                if (valid) {
                    drawArc(
                        color = CarbonGold, startAngle = -90f, sweepAngle = 360f * percent / 100f,
                        useCenter = false, topLeft = Offset(inset, inset), size = arcSize,
                        style = Stroke(width = stroke, cap = StrokeCap.Round)
                    )
                }
            }
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                    text = if (valid) "$percent%" else "--",
                    color = if (valid) CarbonText else CarbonMuted,
                    fontSize = 19.sp,
                    fontWeight = FontWeight.Bold,
                    fontFamily = FontFamily.Monospace
                )
                if (charging) Icon(Icons.Rounded.BatteryChargingFull, contentDescription = "充电中", tint = CarbonGold, modifier = Modifier.size(14.dp))
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(label, color = CarbonText, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
        Text(
            text = when { charging -> "充电中"; valid -> "已读取"; else -> "暂不可获取" },
            color = CarbonMuted,
            fontSize = 10.sp
        )
    }
}

@Composable
private fun NoiseControlPanel(onOpenEarbudsSettings: () -> Unit) {
    MatteGoldCard(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(15.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("噪声控制", color = CarbonText, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.weight(1f))
                Text("耳机控制入口", color = CarbonGold, fontSize = 10.sp)
            }
            Spacer(Modifier.height(12.dp))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(30.dp))
                    .background(Color(0xFF343433))
                    .padding(4.dp),
                horizontalArrangement = Arrangement.spacedBy(3.dp)
            ) {
                listOf("降噪", "通透", "关闭").forEach { mode ->
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(26.dp))
                            .clickable(onClick = onOpenEarbudsSettings)
                            .padding(vertical = 10.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(mode, color = CarbonText, fontSize = 12.sp, fontWeight = FontWeight.Medium)
                    }
                }
            }
            Spacer(Modifier.height(7.dp))
            Text("点按打开 realme 耳机控制；当前模式暂未从耳机读取", color = CarbonMuted, fontSize = 10.sp)
        }
    }
}

@Composable
private fun DeviceShortcutTiles(
    onOpenEarbudsSettings: () -> Unit,
    onOpenBluetooth: () -> Unit
) {
    Row(horizontalArrangement = Arrangement.spacedBy(11.dp), modifier = Modifier.fillMaxWidth()) {
        MatteGoldCard(modifier = Modifier.weight(1f).clickable(onClick = onOpenEarbudsSettings)) {
            Column(modifier = Modifier.padding(14.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("电竞模式", color = CarbonText, fontSize = 14.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                    Icon(Icons.Rounded.AutoAwesome, contentDescription = null, tint = CarbonGold, modifier = Modifier.size(22.dp))
                }
                Spacer(Modifier.height(4.dp))
                Text("低延迟模式 · 前往耳机设置", color = CarbonMuted, fontSize = 10.sp, lineHeight = 14.sp)
                Spacer(Modifier.height(12.dp))
                Text("打开控制", color = CarbonGold, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
            }
        }
        MatteGoldCard(modifier = Modifier.weight(1f).clickable(onClick = onOpenBluetooth)) {
            Column(modifier = Modifier.padding(14.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("双设备连接", color = CarbonText, fontSize = 14.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                    Icon(Icons.Rounded.Bluetooth, contentDescription = null, tint = CarbonGold, modifier = Modifier.size(22.dp))
                }
                Spacer(Modifier.height(4.dp))
                Text("多设备管理 · 前往蓝牙设置", color = CarbonMuted, fontSize = 10.sp, lineHeight = 14.sp)
                Spacer(Modifier.height(12.dp))
                Text("打开设置", color = CarbonGold, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

'''
text = text[:start] + new_device_ui + text[end:]
text = replace_once(text, '        Icons.Rounded.AutoAwesome to "联动",', '        Icons.Rounded.AutoAwesome to "音效",', "bottom navigation audio label")
text = text.replace('PageHeading(eyebrow = "SMART LINK", title = "联动", subtitle = "自动化规则与耳机工具")',
                    'PageHeading(eyebrow = "SOUND & SMART LINK", title = "音效", subtitle = "音频工具与智能联动")', 1)
old_nav = '''            .background(Brush.horizontalGradient(listOf(Color(0xE8142036), Color(0xE91A2944), Color(0xE8122038))))
            .border(1.dp, Color.White.copy(alpha = 0.16f), RoundedCornerShape(25.dp))'''
new_nav = '''            .background(Brush.verticalGradient(listOf(Color(0xFF242423), Color(0xFF171716))))
            .border(1.dp, CarbonGold.copy(alpha = 0.40f), RoundedCornerShape(25.dp))'''
text = replace_once(text, old_nav, new_nav, "bottom navigation carbon shell")
text = text.replace('preset.primary.copy(alpha = 0.18f)', 'CarbonGold.copy(alpha = 0.13f)', 1)
text = text.replace('tint = if (active) preset.primary else AuroraSubtext', 'tint = if (active) CarbonGold else CarbonMuted', 1)
text = text.replace('color = if (active) AuroraIce else AuroraSubtext', 'color = if (active) CarbonText else CarbonMuted', 1)
write(p, text)

print("Applied compile fixes, safe 0x8106 sentinel handling, Fast Pair battery stream, 10s BLE scan and black/gold UI.")
