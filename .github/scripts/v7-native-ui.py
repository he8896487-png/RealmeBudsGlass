from pathlib import Path
import sys
p=Path(sys.argv[1])/'app/src/main/java/com/realme/budsglass/MainActivity.kt'
s=p.read_text()
a=s.index('    PageHeading(',s.index('private fun DevicePage('))
b=s.index('\n@Composable\nprivate fun DeviceHeroPanel',a)
s=s[:a]+'''    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Text("REALME  /  BUDS GLASS", color = preset.primary, fontSize = 11.sp, fontWeight = FontWeight.Bold)
        Text("耳机控制中心", color = AuroraIce, fontSize = 30.sp, fontWeight = FontWeight.Bold)
    }
    LiquidGlassCard(
        modifier = Modifier.fillMaxWidth(),
        cornerRadius = 34.dp,
        tilt = tilt,
        intensity = settings.glassIntensity,
        tint = preset.tint,
        accentPrimary = preset.primary,
        accentSecondary = preset.secondary,
        accentTertiary = preset.tertiary,
        shimmerEnabled = false
    ) {
        Column(modifier = Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                Text(if (status.isConnected) "●  已连接" else "○  等待连接", color = preset.primary, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                Box(Modifier.size(38.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.10f)).clickable(onClick = onRefresh), contentAlignment = Alignment.Center) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "刷新", tint = AuroraIce, modifier = Modifier.size(18.dp))
                }
            }
            BudsProductIllustration(preset)
            Text("realme Buds T200 Lite", color = AuroraIce, fontSize = 23.sp, fontWeight = FontWeight.Bold)
            Text(status.statusMessage, color = AuroraSubtext, fontSize = 12.sp)
            Row(modifier = Modifier.fillMaxWidth().padding(top = 12.dp), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
                BatteryRingItem("左耳", status.leftBatteryPercent, status.leftCharging, preset.primary, 64.dp)
                BatteryRingItem("右耳", status.rightBatteryPercent, status.rightCharging, preset.secondary, 64.dp)
                BatteryRingItem("充电盒", status.caseBatteryPercent, status.caseCharging, preset.tertiary, 64.dp)
            }
            Text("来源：${status.batterySource} · 未知显示 --", color = AuroraSubtext, fontSize = 11.sp)
        }
    }
    FluidCloudCapsulePreview(status = status, onPushToFluidCloud = onPushFluidCloud)
    QuickActionDock(
        tilt = tilt, intensity = settings.glassIntensity,
        onOpenBluetooth = onOpenBluetooth, onOpenEarbudsSettings = onOpenEarbudsSettings,
        onPushFluidCloud = onPushFluidCloud, onPreviewPopup = onPreviewPopup
    )
    DiagnosticQuickEntry(status = status, preset = preset, onRunDiagnostic = onRunDiagnostic)
}
''' + s[b:]
p.write_text(s)
