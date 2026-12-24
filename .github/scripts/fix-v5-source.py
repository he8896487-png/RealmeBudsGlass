#!/usr/bin/env python3
"""Apply narrowly scoped compile fixes to the V5 source archive after extraction."""

from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: fix-v5-source.py <extracted-project-directory>")

root = Path(sys.argv[1])
automation = root / "app/src/main/java/com/realme/budsglass/ui/components/AutomationCard.kt"
gyroscope = root / "app/src/main/java/com/realme/budsglass/ui/glass/GyroscopeSensor.kt"

for path in (automation, gyroscope):
    if not path.is_file():
        raise SystemExit(f"Expected Kotlin source file not found: {path}")

# AutomationCard uses Material 3 Slider but the original file omitted its imports.
text = automation.read_text(encoding="utf-8")
missing = [
    "import androidx.compose.material3.Slider\n",
    "import androidx.compose.material3.SliderDefaults\n",
]
anchor = "import androidx.compose.material3.SwitchDefaults\n"
if any(item not in text for item in missing):
    if anchor not in text:
        raise SystemExit("Could not find the import anchor in AutomationCard.kt")
    insert = "".join(item for item in missing if item not in text)
    text = text.replace(anchor, anchor + insert, 1)
    automation.write_text(text, encoding="utf-8")

# SensorManager is nullable; guard it as well as the selected sensor before use.
text = gyroscope.read_text(encoding="utf-8")
old = """        if (gravity != null) {
            manager.registerListener(listener, gravity, SensorManager.SENSOR_DELAY_UI)
        }"""
new = """        if (manager != null && gravity != null) {
            manager.registerListener(listener, gravity, SensorManager.SENSOR_DELAY_UI)
        }"""
if old in text:
    text = text.replace(old, new, 1)
    gyroscope.write_text(text, encoding="utf-8")
elif new not in text:
    raise SystemExit("Could not find the expected nullable SensorManager block in GyroscopeSensor.kt")

print("Applied V5 Kotlin compile fixes: Material 3 Slider imports and nullable SensorManager guard.")
