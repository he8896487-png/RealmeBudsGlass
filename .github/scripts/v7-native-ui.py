from pathlib import Path
import sys
p=Path(sys.argv[1])/'app/src/main/java/com/realme/budsglass/MainActivity.kt'
s=p.read_text()
start=s.index('@Composable\nprivate fun DevicePage(')
end=s.index('@Composable\nprivate fun DeviceHeroPanel(',start)
s=s[:start]+'''@Composable
private fun DevicePage(
    status: BudsStatus, settings: AppSettings, tilt: Offset, preset: GlassPreset,
    onRefresh: () -> Unit, onOpenBluetooth: () -> Unit, onOpenEarbudsSettings: () -> Unit,
    onPushFluidCloud: () -> Unit, onPreviewPopup: () -> Unit, onRunDiagnostic: () -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("REALME  /  BUDS GLASS  •  7.0", color = CarbonGold, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
        Text("耳机控制中心", color = CarbonText, fontSize = 30.sp, fontWeight = FontWeight.Bold)
    }
    MatteGoldCard(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                Text(if (status.isConnected) "●  已连接" else "○  等待连接", color = CarbonGold, fontSize = 12.sp)
                Box(Modifier.size(38.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.10f)).clickable(onClick = onRefresh), contentAlignment = Alignment.Center) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "刷新", tint = CarbonText, modifier = Modifier.size(18.dp))
                }
            }
            BudsProductIllustration()
            Text("realme Buds T200 Lite", color = CarbonText, fontSize = 23.sp, fontWeight = FontWeight.Bold)
            Text(status.statusMessage, color = CarbonMuted, fontSize = 12.sp)
        }
    }
    BatteryRingsPanel(status = status, onRunDiagnostic = onRunDiagnostic)
    NoiseControlPanel(onOpenEarbudsSettings = onOpenEarbudsSettings)
    DeviceShortcutTiles(onOpenEarbudsSettings = onOpenEarbudsSettings, onOpenBluetooth = onOpenBluetooth)
    Text("数据来源：${status.batterySource} · 未知显示 --", color = CarbonMuted, fontSize = 11.sp)
}

''' + s[end:]
p.write_text(s)
