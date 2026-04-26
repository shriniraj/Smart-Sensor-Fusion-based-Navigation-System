import RPi.GPIO as GPIO
import time
import requests
import smbus

# ---------------- GPIO SETUP ----------------
GPIO.setmode(GPIO.BCM)

# Motor Pins
IN1, IN2, IN3, IN4 = 26, 19, 13, 6
GPIO.setup(IN1, GPIO.OUT)
GPIO.setup(IN2, GPIO.OUT)
GPIO.setup(IN3, GPIO.OUT)
GPIO.setup(IN4, GPIO.OUT)

# Encoder Pins
CLK, DT, SW = 22, 27, 17
GPIO.setup(CLK, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(DT, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(SW, GPIO.IN, pull_up_down=GPIO.PUD_UP)

# ---------------- MPU6050 SETUP ----------------
MPU_ADDR = 0x68
bus = smbus.SMBus(1)
time.sleep(0.5)  # stabilize sensor
bus.write_byte_data(MPU_ADDR, 0x6B, 0)

# ---------------- URL ----------------
GET_URL  = "https://esskay-012024.live/raspberrymotor/get_motor.php"
POST_URL = "https://esskay-012024.live/raspberrymotor/insert_data.php"

# ---------------- VARIABLES ----------------
speed = 0
last_CLK = GPIO.input(CLK)

# MPU timing
last_mpu_time = 0
mpu_interval = 3


acc_x = acc_y = acc_z = 0
accident = "No"

# ---------------- MOTOR FUNCTIONS ----------------
def stop():
    GPIO.output([IN1, IN2, IN3, IN4], 0)

def forward():
    GPIO.output(IN1,1); GPIO.output(IN2,0)
    GPIO.output(IN3,1); GPIO.output(IN4,0)

def backward():
    GPIO.output(IN1,0); GPIO.output(IN2,1)
    GPIO.output(IN3,0); GPIO.output(IN4,1)

def left():
    GPIO.output(IN1,0); GPIO.output(IN2,1)
    GPIO.output(IN3,1); GPIO.output(IN4,0)

def right():
    GPIO.output(IN1,1); GPIO.output(IN2,0)
    GPIO.output(IN3,0); GPIO.output(IN4,1)

# ---------------- MPU SAFE READ ----------------
def read_raw_safe(addr):
    for _ in range(3):  # retry 3 times
        try:
            high = bus.read_byte_data(MPU_ADDR, addr)
            low  = bus.read_byte_data(MPU_ADDR, addr+1)
            val = (high << 8) | low
            return val - 65536 if val > 32768 else val
        except:
            time.sleep(0.01)
    raise Exception("MPU Read Failed")

# ---------------- MAIN LOOP ----------------
try:
   while True:

        # -------- 1. GET COMMAND --------
        try:
            cmd = requests.get(GET_URL, timeout=1).text.strip()
        except:
            cmd = "stop"

        # -------- MOTOR --------
        if cmd == "forward": forward()
        elif cmd == "backward": backward()
        elif cmd == "left": left()
        elif cmd == "right": right()
        else: stop()

        # -------- 2. ENCODER --------
        clk = GPIO.input(CLK)
        dt  = GPIO.input(DT)

        if clk != last_CLK:
            speed += 5 if dt != clk else -5
            speed = max(-100, min(100, speed))

        last_CLK = clk

        # Button debounce + reset
        if GPIO.input(SW) == 0:
            time.sleep(0.05)
            if GPIO.input(SW) == 0:
                speed = 0
                print("🔘 Reset → Stop")
                time.sleep(0.5)

        # -------- 3. MPU EVERY 3 SEC --------
        current_time = time.time()

  if current_time - last_mpu_time >= mpu_interval:
            try:
                acc_x = read_raw_safe(0x3B) / 16384.0
                acc_y = read_raw_safe(0x3D) / 16384.0
                acc_z = read_raw_safe(0x3F) / 16384.0

                accident = "Accident" if acc_x < 0 else "No"

            except Exception as e:
                print("⚠ MPU Error:", e)
                accident = "No"

            last_mpu_time = current_time

        # -------- 4. SEND DATA --------
        try:
            requests.get(POST_URL, params={
                "speed": speed,
                "command": cmd,
                "accident": accident
            }, timeout=1)
        except:
            print("⚠ Server send failed")

        # -------- 5. DISPLAY --------
        if speed > 0:
            spd_text = f"Forward {speed}"
        elif speed < 0:
            spd_text = f"Reverse {abs(speed)}"
        else:
            spd_text = "Stop"

        print(f"CMD: {cmd} | SPEED: {spd_text} | ACCIDENT: {accident}")
        print(f"MPU -> X:{acc_x:.2f} Y:{acc_y:.2f} Z:{acc_z:.2f}")
        print("--------------------------------------------------")

        time.sleep(0.2)

except KeyboardInterrupt:
    GPIO.cleanup()
    print("Stopped")
