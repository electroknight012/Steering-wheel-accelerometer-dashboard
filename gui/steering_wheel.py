#!/usr/bin/env python3
"""
Steering Wheel Fatigue Detection – Real-time Visualisation
Reads CSV from Arduino (ax,ay,az,deviation,score,direction)
and renders a steering wheel that follows the accelerometer.
"""

import sys
import math
import serial
import serial.tools.list_ports
import pygame

# ── Settings ─────────────────────────────────────────────────────────
SERIAL_PORT = "/dev/cu.usbserial-1410"   # change if needed
BAUD_RATE = 115200
WIN_W, WIN_H = 800, 600

# Colours
BG       = (30, 30, 30)
WHEEL_C  = (180, 180, 180)
GRIP_C   = (90, 90, 90)
HUB_C    = (60, 60, 60)
TEXT_C    = (220, 220, 220)
DIR_LEFT = (255, 100, 100)
DIR_RIGHT= (100, 200, 255)
DIR_CTR  = (100, 255, 100)

# How much the wheel visually rotates per unit of deviation
# MPU6050 ±2g range → max ~16384 per g.  Typical steering micro-
# movements are a few hundred units; map ±2000 → ±45°.
MAX_DEV  = 2000.0
MAX_ANGLE= 45.0   # degrees


# ── Helpers ──────────────────────────────────────────────────────────
def map_deviation_to_angle(dev: float) -> float:
    """Map accelerometer deviation to a steering-wheel rotation angle."""
    clamped = max(-MAX_DEV, min(MAX_DEV, dev))
    return (clamped / MAX_DEV) * MAX_ANGLE


def draw_steering_wheel(surface, cx, cy, radius, angle_deg):
    """Draw a simple steering-wheel graphic rotated by *angle_deg*."""
    angle = math.radians(angle_deg)

    # Outer ring (thick circle via many line segments)
    points = 64
    outer_pts = []
    for i in range(points):
        a = 2 * math.pi * i / points + angle
        outer_pts.append((cx + radius * math.cos(a),
                          cy + radius * math.sin(a)))
    pygame.draw.polygon(surface, WHEEL_C, outer_pts, 6)

    inner_r = radius * 0.85
    inner_pts = []
    for i in range(points):
        a = 2 * math.pi * i / points + angle
        inner_pts.append((cx + inner_r * math.cos(a),
                          cy + inner_r * math.sin(a)))
    pygame.draw.polygon(surface, WHEEL_C, inner_pts, 3)

    # Three spokes at 120° apart
    for spoke in range(3):
        a = angle + math.radians(spoke * 120 - 90)
        ex = cx + inner_r * math.cos(a)
        ey = cy + inner_r * math.sin(a)
        pygame.draw.line(surface, WHEEL_C, (cx, cy), (ex, ey), 5)

    # Hub
    pygame.draw.circle(surface, HUB_C, (int(cx), int(cy)), int(radius * 0.18))
    pygame.draw.circle(surface, WHEEL_C, (int(cx), int(cy)), int(radius * 0.18), 2)

    # Grip markers (two arcs at 9-o'clock and 3-o'clock)
    for side in (-1, 1):
        ga = angle + math.radians(side * 90)
        gx = cx + (radius * 0.925) * math.cos(ga)
        gy = cy + (radius * 0.925) * math.sin(ga)
        pygame.draw.circle(surface, GRIP_C, (int(gx), int(gy)), int(radius * 0.08))

    # Top marker (12-o'clock indicator)
    ta = angle + math.radians(-90)
    tx = cx + radius * math.cos(ta)
    ty = cy + radius * math.sin(ta)
    pygame.draw.circle(surface, (255, 200, 50), (int(tx), int(ty)), 8)


# ── Main ─────────────────────────────────────────────────────────────
def main():
    pygame.init()
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    pygame.display.set_caption("Steering Wheel – Fatigue Detection")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("monospace", 20)
    font_big = pygame.font.SysFont("monospace", 28, bold=True)

    # Serial connection
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.05)
        print(f"Connected to {SERIAL_PORT}")
    except serial.SerialException as e:
        print(f"Could not open {SERIAL_PORT}: {e}")
        print("Available ports:")
        for p in serial.tools.list_ports.comports():
            print(f"  {p.device} – {p.description}")
        sys.exit(1)

    # State
    angle = 0.0
    deviation = 0
    score = 0
    direction = "CENTER"
    ax = ay = az = 0

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        # Read all available serial lines, keep the latest
        while ser.in_waiting:
            try:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if "," in line:
                    parts = line.split(",")
                    if len(parts) >= 6:
                        ax = int(parts[0])
                        ay = int(parts[1])
                        az = int(parts[2])
                        deviation = int(parts[3])
                        score = int(parts[4])
                        direction = parts[5].strip()
            except (ValueError, IndexError):
                pass

        # Update angle smoothly
        target = map_deviation_to_angle(deviation)
        angle += (target - angle) * 0.3  # smooth interpolation

        # ── Draw ─────────────────────────────────────────────────────
        screen.fill(BG)

        # Steering wheel
        wheel_cx = WIN_W // 2
        wheel_cy = WIN_H // 2 + 20
        wheel_r  = 180
        draw_steering_wheel(screen, wheel_cx, wheel_cy, wheel_r, angle)

        # Direction colour
        if direction == "LEFT":
            dir_col = DIR_LEFT
        elif direction == "RIGHT":
            dir_col = DIR_RIGHT
        else:
            dir_col = DIR_CTR

        # HUD text
        y = 15
        for label, val in [("Direction", direction),
                           ("Deviation", str(deviation)),
                           ("Score", str(score)),
                           ("AX", str(ax)),
                           ("AY", str(ay)),
                           ("AZ", str(az))]:
            txt = font.render(f"{label}: {val}", True, TEXT_C)
            screen.blit(txt, (20, y))
            y += 28

        # Big direction label
        dir_txt = font_big.render(direction, True, dir_col)
        dx = WIN_W - dir_txt.get_width() - 30
        screen.blit(dir_txt, (dx, 20))

        # Angle indicator
        ang_txt = font.render(f"Angle: {angle:+.1f}°", True, TEXT_C)
        screen.blit(ang_txt, (WIN_W - ang_txt.get_width() - 30, 60))

        pygame.display.flip()
        clock.tick(60)

    ser.close()
    pygame.quit()


if __name__ == "__main__":
    main()
