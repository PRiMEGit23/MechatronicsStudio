"""Controller boards, single-board computers, sensor/driver/power/radio modules and displays.

Board outlines and mounting holes come from the makers' drawings where marked "datasheet";
modules marked "typical" are the common clone boards, whose sizes vary by about ±1 mm between
sellers: measure yours before a tight fit.
"""
from .build import Part


def _board(name, cat, L, W, color="pcb", t=1.6, holes=(), hole_d=3.2, source="typical", desc="", mount="", tags=""):
    p = Part(name, cat, "boards", desc, source, mount or (f"{len(holes)} × Ø{hole_d} mm holes" if holes else "no holes"), tags)
    p.board = (L, W, t)
    p.box(L, W, t, (0, 0, 0), color, "PCB")
    for x, y in holes:
        p.hole(hole_d, t + 0.2, (x, y, -0.1))
    return p


def relay_slot(ch, L, W, i):
    """Where relay i of a ch-channel module sits (its lower-left corner): under its screw terminal."""
    per_row = ch if ch <= 8 else 8
    x = 6.0 + (i % per_row) * (L - 12) / max(per_row, 1)
    y_top = (W - 4.0 if i < 8 else W - 34.0) - 4.0
    return x - 1.0, max(2.0, y_top - 19.0)


def boards():
    out = []
    # ---------------------------------------------------------------------------------- Arduino
    uno_holes = [(13.97, 2.54), (15.24, 50.8), (66.04, 7.62), (66.04, 35.56)]
    for name, color in (("Arduino Uno R3", "pcb_teal"), ("Arduino Leonardo", "pcb_teal"), ("Arduino Uno R4 Minima", "pcb_teal")):
        p = _board(name, "Controller boards", 68.58, 53.34, color, holes=uno_holes, source="datasheet",
                   desc="Arduino Uno-format board; holes and outline from the Arduino drawing, parts placed as on the board.",
                   tags="arduino uno atmega328 shield")
        p.box(16.0, 12.0, 10.9, (-6.3, 32.0, 1.6), "metal")              # USB-B
        p.box(13.7, 9.0, 11.0, (-1.8, 3.3, 1.6), "black")                 # barrel jack
        p.header_female(10, (17.27, 50.04, 1.6))
        p.header_female(8, (44.45, 50.04, 1.6))
        p.header_female(8, (26.42, 0.76, 1.6))
        p.header_female(6, (49.28, 0.76, 1.6))
        p.box(35.6, 7.6, 3.3, (30.0, 10.0, 1.6), "black")                 # DIP-28 MCU
        out.append(p)
    mega_holes = uno_holes + [(90.17, 50.8), (96.52, 2.54)]
    for name in ("Arduino Mega 2560 R3", "Arduino Due"):
        p = _board(name, "Controller boards", 101.6, 53.34, "pcb_teal", holes=mega_holes, source="datasheet",
                   desc="Arduino Mega-format board; holes and outline from the Arduino drawing.", tags="arduino mega 2560 due")
        p.box(16.0, 12.0, 10.9, (-6.3, 32.0, 1.6), "metal")
        p.box(13.7, 9.0, 11.0, (-1.8, 3.3, 1.6), "black")
        p.header_female(10, (17.27, 50.04, 1.6))
        p.header_female(8, (44.45, 50.04, 1.6))
        p.header_female(8, (64.77, 50.04, 1.6))
        p.header_female(8, (26.42, 0.76, 1.6))
        p.header_female(8, (49.28, 0.76, 1.6))
        p.header_female(8, (69.6, 0.76, 1.6))
        k = len(p.cmds)
        p.box(5.08, 45.72, 8.5, (93.98, 3.81, 1.6), "black")              # 2 × 18 header
        p.mark_placeholder(k)
        p.box(14, 14, 1.4, (55, 22, 1.6), "black")
        out.append(p)
    for name, L, W in (("Arduino Nano", 43.18, 17.78), ("Arduino Nano Every", 45.0, 18.0), ("Arduino Nano ESP32", 45.0, 18.0),
                       ("Arduino Nano 33 IoT", 45.0, 18.0)):
        p = _board(name, "Controller boards", L, W, "pcb_teal", holes=[(1.27, 1.27), (L - 1.27, 1.27), (1.27, W - 1.27), (L - 1.27, W - 1.27)],
                   hole_d=1.7, desc="Nano-format board, 0.6 in (15.24 mm) between pin rows.", tags="arduino nano")
        p.box(7.5, 5.0, 2.6, (-1.3, W / 2 - 2.5, 1.6), "metal")
        k = len(p.cmds)
        p.box(L - 6, 2.54, 2.5, (3.8, 0.0, -2.5), "black")
        p.box(L - 6, 2.54, 2.5, (3.8, W - 2.54, -2.5), "black")
        p.pins(15, 2.54, (3.8 + 1.27, 1.27, -2.5), 2, length=9, below=6.0, pitch2=15.24)
        p.mark_placeholder(k)
        p.box(7, 7, 1.0, (L / 2 - 3.5, W / 2 - 3.5, 1.6), "black")
        out.append(p)
    p = _board("Arduino Pro Mini", "Controller boards", 33.0, 18.0, "pcb_blue", desc="Pro Mini 5 V/3.3 V clone.", tags="arduino pro mini")
    p.box(7, 7, 1.0, (13, 5.5, 1.6), "black")
    out.append(p)
    p = _board("Arduino Micro", "Controller boards", 48.0, 18.0, "pcb_teal", tags="arduino micro leonardo 32u4")
    p.box(7.5, 5.0, 2.6, (-1.3, 6.5, 1.6), "metal")
    out.append(p)
    # ---------------------------------------------------------------------------------- ESP / WiFi
    for name, L, W, color, desc in (
            ("ESP32 DevKitC V4", 55.0, 28.0, "pcb_black", "ESP32-WROOM-32 DevKitC, 38 pins, rows 25.4 mm apart."),
            ("ESP32 DevKit V1 (30 pin)", 51.5, 28.5, "pcb_black", "30-pin ESP32 DevKit clone."),
            ("ESP32-S3-DevKitC-1", 62.7, 25.5, "pcb_black", "ESP32-S3-WROOM-1 DevKitC-1, two USB-C."),
            ("ESP32-C3-DevKitM-1", 54.0, 25.4, "pcb_black", "ESP32-C3 DevKitM."),
            ("NodeMCU ESP8266 v2", 48.0, 26.0, "pcb_blue", "NodeMCU Amica (v2), ESP-12E."),
            ("NodeMCU ESP8266 v3 (LoLin)", 58.0, 31.0, "pcb_black", "LoLin NodeMCU v3, wide."),
    ):
        p = _board(name, "Controller boards", L, W, color, holes=[(2.5, 2.5), (L - 2.5, 2.5), (2.5, W - 2.5), (L - 2.5, W - 2.5)],
                   hole_d=3.0, desc=desc, tags="esp32 esp8266 wifi bluetooth devkit")
        p.box(18.0, 25.5, 3.1, (L - 18.0 - 0.5, W / 2 - 12.75, 1.6), "metal", "Module")
        p.box(7.5, 9.0, 3.2, (-1.0, W / 2 - 4.5, 1.6), "metal")
        n = int((L - 6) // 2.54)
        k = len(p.cmds)
        p.box(n * 2.54, 2.54, 2.5, (3.0, 0.3, -2.5), "black")
        p.box(n * 2.54, 2.54, 2.5, (3.0, W - 2.84, -2.5), "black")
        p.mark_placeholder(k)
        out.append(p)
    for name, L, W, color in (("Wemos D1 mini", 34.2, 25.6, "pcb_blue"), ("Wemos D1 mini ESP32", 39.0, 31.4, "pcb_black"),
                              ("ESP32-C3 SuperMini", 22.5, 18.0, "pcb_blue"), ("Seeed XIAO ESP32-C3", 21.0, 17.5, "pcb_blue"),
                              ("Seeed XIAO ESP32-S3", 21.0, 17.5, "pcb_blue"), ("Seeed XIAO RP2040", 21.0, 17.5, "pcb_blue")):
        p = _board(name, "Controller boards", L, W, color, desc="Thumb-size board.", tags="esp32 xiao mini wemos")
        p.box(min(18, L - 4), min(16, W - 4), 2.5, (2, (W - min(16, W - 4)) / 2, 1.6), "metal", "Shield")
        p.box(8.9, 7.4, 3.2, (-1.0, W / 2 - 3.7, 1.6), "metal")
        out.append(p)
    p = Part("ESP32-WROOM-32 module", "Controller boards", "boards", "Bare Wi-Fi/BT module for your own PCB (castellated).",
             "datasheet", "solder to PCB", "esp32 module wroom")
    p.box(18.0, 25.5, 0.8, (0, 0, 0), "pcb_black")
    p.box(15.8, 17.6, 2.3, (1.1, 0.5, 0.8), "metal")
    out.append(p)
    p = Part("ESP32-S3-WROOM-1 module", "Controller boards", "boards", "Bare ESP32-S3 module (castellated).", "datasheet",
             "solder to PCB", "esp32 s3 module")
    p.box(18.0, 25.5, 0.8, (0, 0, 0), "pcb_black")
    p.box(15.8, 18.0, 2.4, (1.1, 0.5, 0.8), "metal")
    out.append(p)
    p = Part("ESP32-CAM", "Controller boards", "boards", "ESP32-CAM with OV2640 camera.", "typical", "no holes", "esp32 camera cam ov2640")
    p.box(40.0, 27.0, 1.0, (0, 0, 0), "pcb_black")
    p.box(18, 25.5, 3.0, (21, 0.75, 1.0), "metal")
    p.box(8.5, 8.5, 5.0, (6, 9.25, 1.0), "black")
    p.cyl(6, 3, (10.25, 13.5, 6.0), "Z", "glass")
    out.append(p)
    p = _board("ESP-01S (ESP8266)", "Controller boards", 24.75, 14.5, "pcb_black", desc="ESP-01S with 2×4 header.", tags="esp8266 esp01")
    p.header_male(4, (2, 3.0, -2.5), rows=2)
    out.append(p)
    # ---------------------------------------------------------------------------------- Raspberry Pi
    pi_holes = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
    for name, eth in (("Raspberry Pi 5", True), ("Raspberry Pi 4 Model B", True), ("Raspberry Pi 3 Model B+", True)):
        p = _board(name, "Single-board computers", 85.0, 56.0, "pcb", t=1.4, holes=pi_holes, hole_d=2.75, source="datasheet",
                   desc="Raspberry Pi B-format; outline and M2.5 holes from the mechanical drawing.", mount="4 × M2.5, 58 × 49 mm",
                   tags="raspberry pi sbc linux")
        k = len(p.cmds)
        p.box(50.8, 5.08, 8.5, (7.1, 50.0, 1.4), "black")                 # 40-pin header
        p.mark_placeholder(k)
        p.box(17.5, 13.3, 15.6, (69.5, 2.0, 1.4), "metal")                # USB pair
        p.box(17.5, 13.3, 15.6, (69.5, 20.0, 1.4), "metal")
        p.box(21.0, 16.0, 13.5, (66.0, 38.0, 1.4), "metal")               # Ethernet
        p.box(9.0, 7.5, 3.2, (6.5, -1.0, 1.4), "metal")                   # USB-C
        p.box(6.5, 7.5, 3.0, (22.0, -1.0, 1.4), "metal")                  # micro HDMI
        p.box(6.5, 7.5, 3.0, (35.5, -1.0, 1.4), "metal")
        p.box(14, 14, 1.2, (25, 25, 1.4), "metal")                        # SoC
        p._jacks = [("rj45", "R", 38.0, 1.4 + 13.5)]
        out.append(p)
    for name in ("Raspberry Pi Zero 2 W", "Raspberry Pi Zero W"):
        p = _board(name, "Single-board computers", 65.0, 30.0, "pcb", t=1.4, holes=[(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)],
                   hole_d=2.75, source="datasheet", mount="4 × M2.5, 58 × 23 mm", tags="raspberry pi zero")
        p.box(8, 5.6, 2.6, (37, -0.5, 1.4), "metal")
        p.box(8, 5.6, 2.6, (49.5, -0.5, 1.4), "metal")
        p.box(11.2, 7.6, 3.3, (8, -0.5, 1.4), "metal")
        p.box(8, 8, 1.2, (24, 11, 1.4), "black")
        out.append(p)
    for name, color in (("Raspberry Pi Pico", "pcb"), ("Raspberry Pi Pico W", "pcb"), ("Raspberry Pi Pico 2", "pcb")):
        p = _board(name, "Controller boards", 51.0, 21.0, color, t=1.0, holes=[(2.0, 4.8), (2.0, 16.2), (49.0, 4.8), (49.0, 16.2)],
                   hole_d=2.1, source="datasheet", mount="4 × M2, 47 × 11.4 mm", tags="raspberry pi pico rp2040 rp2350")
        p.box(7.5, 8.0, 2.8, (-1.3, 6.5, 1.0), "metal")
        p.box(7, 7, 0.9, (20, 7, 1.0), "black")
        if name.endswith("W"):
            p.box(10, 10, 1.5, (38, 5.5, 1.0), "metal")
        out.append(p)
    p = _board("Raspberry Pi Camera Module 3", "Single-board computers", 25.0, 24.0, "pcb", t=1.0,
               holes=[(2.0, 2.0), (23.0, 2.0), (2.0, 14.5), (23.0, 14.5)], hole_d=2.2, source="datasheet",
               mount="4 × M2, 21 × 12.5 mm", tags="raspberry pi camera")
    p.box(8.5, 8.5, 4.5, (8.25, 11.5, 1.0), "black")
    p.cyl(6, 2, (12.5, 15.75, 5.5), "Z", "glass")
    out.append(p)
    p = _board("BeagleBone Black", "Single-board computers", 86.36, 54.61, "pcb_black", holes=[(14.61, 3.18), (14.61, 51.44), (80.01, 6.35), (80.01, 48.26)],
               hole_d=3.2, source="datasheet", tags="beaglebone sbc")
    p.box(22, 16, 13.5, (-2, 18, 1.6), "metal")
    out.append(p)
    p = _board("NVIDIA Jetson Orin Nano Dev Kit", "Single-board computers", 100.0, 79.0, "pcb_black", holes=[(4, 4), (96, 4), (4, 75), (96, 75)],
               hole_d=3.2, tags="jetson nvidia ai")
    p.box(70, 45, 28, (15, 20, 1.6), "dark", "Heatsink")
    out.append(p)
    # ---------------------------------------------------------------------------------- other MCU boards
    for name, L, W, color, tags in (("STM32 Blue Pill (F103C8)", 53.0, 22.6, "pcb_blue", "stm32 bluepill"),
                                    ("STM32 Black Pill (F411)", 52.8, 20.8, "pcb_black", "stm32 blackpill"),
                                    ("Teensy 4.0", 35.56, 17.78, "pcb", "teensy"), ("Teensy 4.1", 60.96, 17.78, "pcb", "teensy"),
                                    ("Adafruit Feather (generic)", 50.8, 22.86, "pcb_black", "feather adafruit"),
                                    ("Arduino Nano RP2040 Connect", 45.0, 18.0, "pcb_teal", "rp2040 nano"),
                                    ("micro:bit V2", 51.6, 42.0, "pcb_black", "microbit"),
                                    ("STM32 Nucleo-64", 82.5, 70.0, "pcb", "stm32 nucleo")):
        p = _board(name, "Controller boards", L, W, color, desc="", tags=tags)
        p.box(min(10, L / 5), min(10, W / 2), 1.2, (L / 2 - 4, W / 2 - 4, 1.6), "black")
        p.box(7.5, 7.5, 2.8, (-1.0, W / 2 - 3.75, 1.6), "metal")
        out.append(p)
    return out


def modules():
    out = []

    def mod(name, cat, L, W, color="pcb_blue", holes=(), hole_d=3.0, desc="", tags="", t=1.6):
        p = _board(name, cat, L, W, color, t=t, holes=holes, hole_d=hole_d, desc=desc, tags=tags)
        return p

    def corners(L, W, e):
        return [(e, e), (L - e, e), (e, W - e), (L - e, W - e)]

    # ---------------------------------------------------------------------------------- sensors
    p = mod("HC-SR04 ultrasonic sensor", "Sensors", 45.0, 20.0, "pcb_blue", corners(45, 20, 1.5), 1.8, "Ultrasonic distance 2–400 cm.", "ultrasonic distance sonar")
    for x in (9.0, 36.0):
        p.cyl(16.0, 12.0, (x, 10.0, 1.6), "Z", "metal")
    k = len(p.cmds)
    p.box(4 * 2.54, 2.54, 2.5, (17.4, 0.5, -2.5), "black")
    p.mark_placeholder(k)
    p.box(3.2, 3.2, 1.0, (21, 14, 1.6), "metal")
    out.append(p)
    p = mod("HC-SR501 PIR motion sensor", "Sensors", 32.3, 24.3, "pcb", [(1.6, 12.15), (30.7, 12.15)], 2.0, "PIR with Fresnel dome.", "pir motion")
    p.cyl(23.0, 12.0, (16.15, 12.15, 1.6), "Z", "white")
    out.append(p)
    for name, L, W, chip, tags in (("MPU-6050 (GY-521) IMU", 21.0, 16.0, 4, "imu accelerometer gyro mpu6050"),
                                   ("MPU-9250 IMU", 25.5, 15.5, 3, "imu mpu9250"),
                                   ("BNO055 IMU (Adafruit)", 26.7, 20.3, 3.8, "imu bno055 orientation"),
                                   ("ICM-20948 IMU", 25.4, 17.8, 3, "imu icm20948"),
                                   ("BME280 sensor", 13.0, 10.5, 2.5, "temperature humidity pressure bme280"),
                                   ("BMP280 sensor", 21.0, 11.5, 2, "pressure bmp280"),
                                   ("SHT31 sensor", 19.0, 13.0, 2.5, "temperature humidity sht31"),
                                   ("VL53L0X ToF sensor", 25.0, 10.7, 2.4, "distance tof laser vl53l0x"),
                                   ("VL53L1X ToF sensor", 25.0, 13.0, 2.4, "distance tof vl53l1x"),
                                   ("APDS-9960 gesture sensor", 20.0, 15.0, 2.4, "gesture color proximity"),
                                   ("TCS34725 colour sensor", 20.3, 20.3, 2.4, "color colour rgb"),
                                   ("INA219 current sensor", 25.5, 22.5, 2, "current power ina219"),
                                   ("ACS712 current sensor", 31.0, 13.0, 4, "current hall acs712"),
                                   ("HMC5883L compass", 18.0, 14.0, 3, "magnetometer compass"),
                                   ("MAX30102 pulse oximeter", 14.0, 14.0, 1.5, "heart rate spo2"),
                                   ("AS5600 magnetic encoder", 23.0, 23.0, 2, "encoder angle magnetic"),
                                   ("ADS1115 ADC", 28.0, 17.5, 2, "adc analog"),
                                   ("DS3231 RTC", 38.0, 22.0, 3, "rtc clock"),
                                   ("HX711 load cell amplifier", 24.0, 16.0, 2, "load cell scale hx711"),
                                   ("MAX6675 thermocouple", 25.0, 15.0, 2, "thermocouple temperature"),
                                   ("DS18B20 module", 21.0, 15.0, 5, "temperature onewire"),
                                   ("LDR light sensor module", 32.0, 14.0, 4, "light ldr photoresistor"),
                                   ("IR obstacle sensor module", 32.0, 14.0, 6, "infrared obstacle"),
                                   ("TCRT5000 line sensor", 32.0, 10.5, 6, "line follower ir"),
                                   ("Sound sensor module (KY-038)", 35.0, 15.0, 6, "microphone sound"),
                                   ("INMP441 I2S microphone", 14.0, 14.0, 1.5, "microphone i2s mems"),
                                   ("Hall sensor module (KY-003)", 25.0, 15.0, 3, "hall magnet"),
                                   ("Soil moisture sensor (capacitive)", 98.0, 23.0, 3, "soil moisture capacitive"),
                                   ("Rain sensor board", 54.0, 40.0, 1, "rain water"),
                                   ("Flame sensor module", 32.0, 14.0, 5, "flame fire ir"),
                                   ("Gas sensor MQ-2 module", 32.0, 22.0, 0, "gas mq2 smoke"),
                                   ("Gas sensor MQ-135 module", 32.0, 22.0, 0, "gas mq135 air quality"),
                                   ("PMS5003 particulate sensor", 50.0, 38.0, 0, "pm2.5 dust air")):
        p = mod(name, "Sensors", L, W, "pcb_blue" if "MQ" not in name else "pcb_blue", [] if L < 18 else [(2.5, W / 2)], 3.0, "", tags)
        if name.startswith("Gas sensor"):
            p.cyl(20.0, 16.0, (16.0, 11.0, 1.6), "Z", "metal")
        elif name.startswith("PMS5003"):
            p.box(50.0, 38.0, 21.0, (0, 0, 0), "metal", "Case")
        elif chip:
            p.box(min(5, L / 3), min(5, W / 3), chip if chip < 6 else 5, (L / 2 - 2.5, W / 2 - 2.5, 1.6), "black")
        out.append(p)
    p = mod("DHT11 module", "Sensors", 28.0, 12.5, "pcb_blue", [], 0, "Temperature/humidity.", "dht11 temperature humidity")
    p.box(15.5, 12.0, 5.5, (6.0, 0.25, 1.6), "blue")
    out.append(p)
    p = Part("DHT22 (AM2302) sensor", "Sensors", "boards", "Temperature/humidity, 4 pins 2.54 mm.", "datasheet", "Ø3 mm hole in tab", "dht22 am2302")
    p.box(15.1, 7.7, 25.1, (-7.55, -3.85, 0), "white")
    p.leads(4, 2.54, (-3.81, 0, 0), d=0.5, length=8)
    out.append(p)
    p = mod("KY-040 rotary encoder", "Sensors", 26.0, 19.0, "pcb_blue", [(2.5, 9.5)], 3.0, "Encoder with push switch, 6 mm D shaft.", "encoder rotary knob")
    p.box(12, 12.5, 6.5, (8, 3.25, 1.6), "metal")
    p.cyl(7, 7, (14, 9.5, 8.1), "Z", "metal")
    p.cyl(6, 12, (14, 9.5, 15.1), "Z", "metal")
    out.append(p)
    p = mod("Joystick module (KY-023)", "Sensors", 34.0, 26.0, "pcb_black", corners(34, 26, 2.5), 3.0, "2-axis joystick.", "joystick thumbstick")
    p.box(16, 16, 11, (9, 5, 1.6), "metal")
    p.cyl(25, 4, (17, 13, 15), "Z", "black")
    out.append(p)
    for cap in (1, 5, 10, 20, 50, 100):
        L = 80.0 if cap <= 20 else (100.0 if cap <= 50 else 130.0)
        s = 12.7 if cap <= 20 else 13.0
        p = Part(f"Load cell bar {cap} kg", "Sensors", "load cells", "Aluminium bar load cell, M4/M5 holes each end.", "typical",
                 "2 × M4 or M5 each end", "load cell weight scale strain")
        p.box(L, s, s, (0, 0, 0), "alu")
        p.hole(4.2, s + 0.2, (5, s / 2, -0.1))
        p.hole(4.2, s + 0.2, (15, s / 2, -0.1))
        p.hole(4.2, s + 0.2, (L - 5, s / 2, -0.1))
        p.hole(4.2, s + 0.2, (L - 15, s / 2, -0.1))
        out.append(p)
    p = Part("FSR 402 force sensor", "Sensors", "boards", "Round force-sensitive resistor, 18 mm.", "datasheet", "adhesive", "force fsr pressure")
    p.cyl(18.0, 0.45, (0, 0, 0), "Z", "tan")
    p.box(7, 38, 0.45, (-3.5, -45, 0), "tan")
    out.append(p)
    # ---------------------------------------------------------------------------------- drivers
    for name in ("A4988 stepper driver", "DRV8825 stepper driver", "TMC2208 stepper driver", "TMC2209 stepper driver", "TMC2226 stepper driver"):
        p = mod(name, "Motor drivers", 20.3, 15.2, "pcb_purple" if "TMC" in name else "pcb_red", [], 0, "StepStick footprint, 2 × 8 pins, rows 12.7 mm.",
                "stepper driver stepstick")
        p.box(8.9, 8.9, 5, (5.7, 3.15, 1.6), "alu", "Heatsink")
        p.pins(8, 2.54, (1.27, 1.27, 0), 2, length=11, below=8.5, pitch2=12.7)
        out.append(p)
    p = mod("L298N motor driver", "Motor drivers", 43.0, 43.0, "pcb_red", corners(43, 43, 3), 3.0, "Dual H-bridge with heatsink.", "l298n dc motor h-bridge")
    p.box(23, 16, 25, (10, 25, 1.6), "black", "Heatsink")
    p.box(10, 7.6, 10, (0, 2, 1.6), "blue")
    p.box(10, 7.6, 10, (33, 2, 1.6), "blue")
    p.box(15, 7.6, 10, (14, 0, 1.6), "blue")
    out.append(p)
    for name, L, W, tags in (("TB6612FNG driver", 20.3, 20.3, "tb6612 dc motor"), ("DRV8833 driver", 18.5, 16.0, "drv8833 dc motor"),
                             ("L9110S driver", 29.2, 23.0, "l9110 dc motor"), ("BTS7960 43 A driver", 50.0, 50.0, "bts7960 high current"),
                             ("ULN2003 stepper board", 35.0, 32.0, "uln2003 28byj-48"), ("PCA9685 16-ch servo driver", 62.5, 25.4, "pca9685 servo pwm"),
                             ("DRV8871 driver", 25.0, 20.0, "drv8871 dc"), ("VNH5019 driver", 30.0, 30.0, "vnh5019 dc"),
                             ("ODrive-style BLDC driver", 140.0, 50.0, "bldc foc"), ("SimpleFOC Mini", 21.0, 26.0, "bldc foc gimbal"),
                             ("ESC 30 A (brushless)", 45.0, 24.0, "esc brushless drone")):
        p = mod(name, "Motor drivers", L, W, "pcb_red", corners(L, W, 2.5) if L > 30 else [], 3.0, "", tags)
        p.box(min(10, L / 3), min(10, W / 3), 2 if "BTS" not in name else 18, (L / 2 - 5, W / 2 - 5, 1.6), "black")
        out.append(p)
    for ch, L, W in ((1, 50.0, 26.0), (2, 50.0, 38.0), (4, 75.0, 55.0), (8, 138.0, 56.0), (16, 180.0, 85.0)):
        p = mod(f"Relay module {ch} channel", "Power and switching", L, W, "pcb_blue", corners(L, W, 3), 3.0, "5 V relay board.", "relay")
        for i in range(ch):
            x0, y0 = relay_slot(ch, L, W, i)
            p.box(15.5, 19.0, 15.3, (x0, y0, 1.6), "blue", f"Relay K{i + 1}")
        out.append(p)
    p = Part("Relay SRD-05VDC-SL-C", "Power and switching", "relays", "Sugar-cube relay, 5 pins.", "datasheet", "PCB", "relay songle")
    p.box(19.0, 15.5, 15.3, (-9.5, -7.75, 0), "blue")
    out.append(p)
    p = Part("Solid-state relay (Fotek SSR-25DA)", "Power and switching", "relays", "Panel SSR.", "typical", "2 × M4, 47.5 mm", "ssr solid state relay")
    p.box(62.5, 45.0, 22.5, (-31.25, -22.5, 0), "black")
    p.box(46, 40, 2, (-23, -20, 22.5), "white")
    p.hole(4.5, 30, (-23.75, 0, -1))
    p.hole(4.5, 30, (23.75, 0, -1))
    out.append(p)
    # ---------------------------------------------------------------------------------- power
    for name, L, W, color, tall, tags in (("LM2596 buck converter", 43.0, 21.0, "pcb_blue", 10, "buck step down lm2596"),
                                          ("XL4015 5 A buck converter", 51.0, 26.5, "pcb_blue", 14, "buck xl4015"),
                                          ("MP1584 mini buck converter", 22.0, 17.0, "pcb", 4, "buck mp1584"),
                                          ("XL6009 boost converter", 43.0, 21.0, "pcb_blue", 10, "boost step up"),
                                          ("MT3608 boost converter", 36.0, 17.0, "pcb_blue", 5, "boost mt3608"),
                                          ("TP4056 Li-ion charger (USB-C)", 25.0, 19.0, "pcb_blue", 2, "charger lithium tp4056"),
                                          ("IP5306 power bank board", 25.0, 21.0, "pcb_blue", 2, "power bank 18650"),
                                          ("AMS1117 3.3 V regulator board", 23.0, 11.0, "pcb_red", 2, "regulator ldo"),
                                          ("USB-C PD trigger board", 23.0, 12.0, "pcb_black", 3, "usb pd power delivery"),
                                          ("3S BMS 20 A", 56.0, 21.0, "pcb_blue", 3, "bms battery protection"),
                                          ("4S BMS 30 A", 60.0, 45.0, "pcb_blue", 3, "bms battery protection"),
                                          ("INA226 power monitor", 23.0, 18.0, "pcb_blue", 2, "current power monitor"),
                                          ("Mini 360 buck converter", 17.0, 11.0, "pcb", 3, "buck mini360")):
        p = mod(name, "Power and switching", L, W, color, corners(L, W, 2.5) if L > 30 else [], 3.0, "", tags)
        if tall >= 8:
            p.cyl(12, tall, (L * 0.3, W / 2, 1.6), "Z", "black")
            p.box(10, 10, 1.6, (L * 0.6, W / 2 - 5, 1.6), "black")
            p.box(6, 9.5, tall, (L * 0.75, W / 2 - 4.75, 1.6), "blue")
        else:
            p.box(min(6, L / 3), min(6, W / 2), tall, (L / 2 - 3, W / 2 - 3, 1.6), "black")
        out.append(p)
    p = Part("Meanwell-style 12 V 5 A PSU (LRS-50)", "Power and switching", "psu", "Enclosed switching supply.", "typical",
             "M3 holes underneath", "psu power supply 12v")
    p.box(99.0, 82.0, 30.0, (0, 0, 0), "alu")
    p.box(30.0, 9.0, 14, (-2, 10, 1), "black")
    out.append(p)
    p = Part("Meanwell-style 24 V 15 A PSU (LRS-350)", "Power and switching", "psu", "Enclosed switching supply.", "typical",
             "M4 holes underneath", "psu power supply 24v")
    p.box(215.0, 115.0, 30.0, (0, 0, 0), "alu")
    out.append(p)
    # ---------------------------------------------------------------------------------- radio / comms / storage
    for name, L, W, tags, ant in (("nRF24L01+ radio", 29.0, 15.0, "nrf24 2.4ghz radio", 0), ("nRF24L01+ PA/LNA radio", 41.0, 16.0, "nrf24 pa lna", 1),
                                  ("HC-05 Bluetooth module", 37.0, 16.0, "bluetooth hc05", 0), ("HC-12 433 MHz radio", 27.0, 13.0, "433mhz radio", 0),
                                  ("SX1278 LoRa module (Ra-02)", 17.0, 16.0, "lora sx1278", 0), ("RFM95W LoRa module", 16.0, 16.0, "lora rfm95", 0),
                                  ("NEO-6M GPS module", 36.0, 24.0, "gps gnss", 2), ("NEO-M8N GPS module", 36.0, 26.0, "gps gnss", 2),
                                  ("SIM800L GSM module", 25.0, 23.0, "gsm gprs sim800", 0), ("RC522 RFID reader", 60.0, 39.0, "rfid nfc rc522", 0),
                                  ("PN532 NFC module", 42.7, 40.4, "nfc pn532", 0), ("MCP2515 CAN module", 44.0, 28.0, "can bus", 0),
                                  ("MAX485 RS-485 module", 44.0, 14.0, "rs485 modbus", 0), ("W5500 Ethernet module", 54.0, 23.0, "ethernet", 0),
                                  ("MicroSD card module", 42.0, 24.0, "sd card storage", 0), ("CP2102 USB-UART", 26.0, 15.0, "usb serial uart", 0),
                                  ("CH340G USB-UART", 30.0, 16.0, "usb serial uart", 0), ("TXS0108E level shifter", 31.0, 15.0, "level shifter", 0),
                                  ("4-ch logic level converter", 16.0, 13.0, "level shifter", 0), ("PCF8574 I2C expander", 42.0, 18.0, "i2c expander", 0),
                                  ("TCA9548A I2C multiplexer", 30.5, 21.0, "i2c mux", 0), ("DFPlayer Mini MP3", 21.0, 21.0, "mp3 audio player", 0),
                                  ("PAM8403 amplifier", 21.0, 18.0, "audio amplifier", 0), ("MAX98357A I2S amplifier", 18.0, 17.0, "audio i2s amp", 0)):
        p = mod(name, "Communication and I/O", L, W, "pcb_blue" if "RFID" not in name else "pcb_blue", corners(L, W, 2.5) if L > 35 else [], 3.0, "", tags)
        p.box(min(8, L / 3), min(8, W / 2), 2, (L / 2 - 4, W / 2 - 4, 1.6), "black")
        if ant == 1:
            p.cyl(6.5, 50, (L, W / 2, 0.8), "X", "black")
        if ant == 2:
            p.box(25, 25, 8, (0, 30, 0), "tan", "Patch antenna")
        out.append(p)
    # ---------------------------------------------------------------------------------- displays
    for name, L, W, vL, vW, color, gl, tags in (
            ("OLED 0.96 in SSD1306 I2C", 27.3, 27.8, 26.7, 19.3, "pcb_blue", 1.4, "oled ssd1306 display 128x64"),
            ("OLED 0.91 in SSD1306 128x32", 38.0, 12.0, 30.0, 11.5, "pcb_blue", 1.2, "oled 128x32"),
            ("OLED 1.3 in SH1106", 35.4, 33.5, 34.5, 23.0, "pcb_blue", 1.5, "oled sh1106"),
            ("OLED 1.5 in SSD1327 grey", 44.5, 37.0, 44.0, 32.0, "pcb_black", 1.5, "oled 128x128"),
            ("LCD 1602 (16x2) with I2C", 80.0, 36.0, 71.2, 24.2, "pcb", 9.5, "lcd 16x2 character hd44780"),
            ("LCD 2004 (20x4) with I2C", 98.0, 60.0, 97.0, 40.0, "pcb", 9.5, "lcd 20x4 character"),
            ("TFT 1.8 in ST7735", 58.0, 34.5, 45.8, 35.0, "pcb_red", 3.0, "tft st7735"),
            ("TFT 2.4 in ILI9341 touch", 72.0, 52.7, 61.0, 44.0, "pcb_red", 4.0, "tft ili9341 touch"),
            ("TFT 2.8 in ILI9341 touch", 86.0, 50.0, 69.0, 50.0, "pcb_red", 4.0, "tft ili9341 touch"),
            ("TFT 3.5 in ILI9488", 98.0, 55.0, 85.0, 55.0, "pcb_red", 4.0, "tft ili9488"),
            ("IPS 1.14 in ST7789", 31.0, 20.0, 30.0, 18.0, "pcb_blue", 2.0, "ips st7789"),
            ("IPS 1.3 in ST7789 240x240", 28.0, 39.0, 27.8, 28.0, "pcb_blue", 2.0, "ips st7789"),
            ("Round GC9A01 1.28 in", 35.0, 35.0, 35.0, 35.0, "pcb_blue", 2.0, "round lcd gc9a01"),
            ("E-paper 2.9 in module", 89.5, 38.0, 79.0, 36.7, "pcb_black", 1.2, "epaper eink"),
            ("E-paper 4.2 in module", 103.0, 78.5, 91.0, 77.0, "pcb_black", 1.2, "epaper eink"),
            ("Raspberry Pi Touch Display 7 in", 194.0, 110.0, 192.96, 110.76, "pcb_black", 5.0, "dsi touchscreen pi"),
            ("HDMI 5 in touchscreen 800x480", 121.0, 77.0, 121.0, 76.0, "pcb_black", 5.0, "hdmi touchscreen"),
            ("Nextion 3.5 in HMI", 100.5, 54.8, 85.0, 54.0, "pcb_black", 5.0, "nextion hmi")):
        p = mod(name, "Displays", L, W, color, corners(L, W, 2.0) if L > 40 else [], 2.5, "", tags)
        p.box(vL, vW, gl, ((L - vL) / 2, (W - vW) / 2 if "LCD" not in name else W - vW - 3, 1.6), "screen", "Screen")
        out.append(p)
    p = Part("7-segment display 0.56 in (1 digit)", "Displays", "displays", "Common-cathode/anode, 10 pins.", "datasheet", "PCB", "7 segment led")
    p.box(12.6, 19.0, 8.0, (-6.3, -9.5, 0), "black")
    out.append(p)
    p = Part("7-segment display 0.56 in (4 digit)", "Displays", "displays", "4-digit, 12 pins.", "datasheet", "PCB", "7 segment led")
    p.box(50.4, 19.0, 8.0, (-25.2, -9.5, 0), "black")
    out.append(p)
    p = mod("TM1637 4-digit display module", "Displays", 42.0, 24.0, "pcb_blue", corners(42, 24, 2.2), 2.2, "", "7 segment tm1637")
    p.box(30.0, 14.0, 7.0, (6, 5, 1.6), "black")
    out.append(p)
    p = mod("MAX7219 8x8 LED matrix module", "Displays", 32.0, 32.0, "pcb_blue", [], 0, "", "led matrix max7219")
    p.box(32, 32, 8, (0, 0, 1.6), "black")
    out.append(p)
    for n in (8, 16, 24, 60):
        p = Part(f"WS2812B ring {n} LEDs", "Displays", "led rings", "Addressable RGB ring.", "typical", "adhesive or screws", "ws2812 neopixel ring rgb")
        od = {8: 32, 16: 44.5, 24: 66, 60: 172}[n]
        p.cyl(od, 1.6, (0, 0, 0), "Z", "pcb_black")
        p.hole({8: 18, 16: 32, 24: 52, 60: 156}[n], 2, (0, 0, -0.2))
        out.append(p)
    for n, L in ((8, 53.0), (30, 1000.0), (60, 1000.0)):
        p = Part(f"WS2812B strip {n} LEDs ({L:g} mm)", "Displays", "led strips", "10 mm wide addressable strip.", "typical", "adhesive", "ws2812 neopixel strip")
        p.box(L, 10.0, 0.6, (0, 0, 0), "white")
        p.box(5.0, 5.0, 1.6, (L / n / 2 - 2.5, 2.5, 0.6), "led_white", "LED")
        p.pattern("LED", n, (1, 0, 0), L / n)
        out.append(p)
    # ---------------------------------------------------------------------------------- prototyping
    for w, l in ((20, 80), (30, 70), (40, 60), (50, 70), (60, 80), (70, 90), (80, 120), (90, 150), (100, 220), (120, 180)):
        p = Part(f"Perfboard {w/10:g} × {l/10:g} cm", "Prototyping", "perfboards", "Double-sided prototype board, 2.54 mm grid.",
                 "typical", "4 × Ø2 mm corner holes", "perfboard protoboard stripboard")
        p.box(l, w, 1.6, (0, 0, 0), "pcb")
        for x, y in ((2, 2), (l - 2, 2), (2, w - 2), (l - 2, w - 2)):
            p.hole(2.0, 2.0, (x, y, -0.2))
        out.append(p)
    for name, L, W in (("Breadboard 170 points", 45.0, 35.0), ("Breadboard 400 points", 82.0, 55.0),
                       ("Breadboard 830 points", 165.0, 55.0), ("Breadboard 1660 points", 165.0, 110.0)):
        p = Part(name, "Prototyping", "breadboards", "Solderless breadboard with adhesive back.", "typical", "adhesive", "breadboard")
        p.box(L, W, 8.5, (0, 0, 0), "white")
        out.append(p)
    for name, L, W in (("Arduino Uno proto shield", 68.58, 53.34), ("Raspberry Pi proto HAT", 65.0, 56.0)):
        p = _board(name, "Prototyping", L, W, "pcb", holes=[(13.97, 2.54), (15.24, 50.8), (66.04, 7.62), (66.04, 35.56)] if "Uno" in name else [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)],
                   hole_d=3.2 if "Uno" in name else 2.75, source="datasheet", tags="shield hat proto")
        out.append(p)
    return out
