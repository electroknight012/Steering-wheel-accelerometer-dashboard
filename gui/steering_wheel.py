#!/usr/bin/env python3
"""
Steering Wheel Fatigue Detection – Real-time Visualisation
Reads CSV from Arduino (ax,ay,az,deviation,score,direction)
and renders a steering wheel that follows the accelerometer.
"""

import sys
import math
import time
import statistics
import serial
import serial.tools.list_ports
import pygame

# ── Settings ─────────────────────────────────────────────────────────
SERIAL_PORT = "/dev/cu.usbserial-1410"   # change if needed
BAUD_RATE = 115200
WIN_W, WIN_H = 1200, 600

# Colours
BG       = (30, 30, 30)
WHEEL_C  = (180, 180, 180)
GRIP_C   = (90, 90, 90)
HUB_C    = (60, 60, 60)
TEXT_C    = (220, 220, 220)
DIR_LEFT = (255, 100, 100)
DIR_RIGHT= (100, 200, 255)
DIR_CTR  = (100, 255, 100)
CHART_LINE = (0, 200, 255)
CHART_GRID = (60, 60, 60)
CHART_BG   = (20, 20, 20)
CHART_WARN = (255, 60, 60)
THRESHOLD_C= (255, 255, 0)
BTN_C      = (0, 180, 100)
BTN_STOP_C = (200, 60, 60)
BTN_TEXT_C = (255, 255, 255)

# Threshold for the chart line (in mg). Line turns red above this.
THRESHOLD_MG = 50.0

# How much the wheel visually rotates per unit of deviation
# MPU6050 ±2g range → max ~16384 per g.  Typical steering micro-
# movements are a few hundred units; map ±8000 → ±180° (full 360° range).
MAX_DEV  = 8000.0
MAX_ANGLE= 180.0   # degrees (full rotation)

# MPU6050 at ±2g range: 16384 LSB = 1g → 1 LSB ≈ 0.061 mg
LSB_TO_MG = 1000.0 / 16384.0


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
    ax = ay = az = 0
    ax_mg = ay_mg = az_mg = 0.0
    direction = "CENTER"
    deviation = 0
    score = 0
    score_buffer = []

    # Rolling window for jitter detection (consecutive differences)
    WINDOW_SIZE = 100
    ax_window = []           # raw AX readings in mg
    ax_deltas = []           # consecutive differences (high-pass filtered)

    # Chart state
    chart_data = []          # list of σ values (one per chart interval)
    last_chart_time = time.time()
    CHART_INTERVAL = 0.2     # seconds between chart updates
    MAX_CHART_POINTS = 300   # show up to 60 seconds at 0.2s intervals
    current_sigma = 0.0      # current rolling std dev in mg

    recording = False
    btn_rect = pygame.Rect(340, 520, 140, 45)

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if btn_rect.collidepoint(event.pos):
                    recording = not recording
                    if recording:
                        # Reset everything when starting
                        chart_data.clear()
                        ax_window.clear()
                        ax_deltas.clear()
                        current_sigma = 0.0
                        last_chart_time = time.time()

        # Read all available serial lines, keep the latest
        while ser.in_waiting:
            try:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if "," in line:
                    parts = line.split(",")
                    if len(parts) >= 3:
                        ax = int(parts[0])
                        ay = int(parts[1])
                        az = int(parts[2])
                        ax_mg = ax * LSB_TO_MG
                        ay_mg = ay * LSB_TO_MG
                        az_mg = az * LSB_TO_MG
                        if recording:
                            # Track consecutive differences to isolate jitter
                            if ax_window:
                                ax_deltas.append(abs(ax_mg - ax_window[-1]))
                                if len(ax_deltas) > WINDOW_SIZE:
                                    ax_deltas.pop(0)
                            ax_window.append(ax_mg)
                            if len(ax_window) > WINDOW_SIZE:
                                ax_window.pop(0)
            except (ValueError, IndexError):
                pass

        if recording:
            # Calculate jitter: stdev of consecutive differences
            # This ignores smooth turns and only detects rapid oscillations
            if len(ax_deltas) >= 2:
                current_sigma = statistics.stdev(ax_deltas)
            else:
                current_sigma = 0.0

            # Push σ to chart at CHART_INTERVAL
            now = time.time()
            if now - last_chart_time >= CHART_INTERVAL:
                chart_data.append(current_sigma)
                if len(chart_data) > MAX_CHART_POINTS:
                    chart_data.pop(0)
                last_chart_time = now

            # Derive steering angle from deviation of latest reading vs rolling mean
            if len(ax_window) >= 2:
                mean_ax = statistics.mean(ax_window)
                deviation_mg = ax_mg - mean_ax
            else:
                deviation_mg = 0.0
            target = map_deviation_to_angle(deviation_mg / LSB_TO_MG)
            angle += (target - angle) * 0.3  # smooth interpolation

            # Determine direction
            if deviation_mg > 200 * LSB_TO_MG:
                direction = "RIGHT"
            elif deviation_mg < -200 * LSB_TO_MG:
                direction = "LEFT"
            else:
                direction = "CENTER"

        # ── Draw ─────────────────────────────────────────────────────
        screen.fill(BG)

        # Steering wheel (left half, offset right to avoid HUD overlap)
        wheel_cx = 370
        wheel_cy = WIN_H // 2 + 20
        wheel_r  = 150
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
                           ("Sigma", f"{current_sigma:.1f} mg"),
                           ("AX", f"{ax_mg:.1f} mg"),
                           ("AY", f"{ay_mg:.1f} mg"),
                           ("AZ", f"{az_mg:.1f} mg")]:
            txt = font.render(f"{label}: {val}", True, TEXT_C)
            screen.blit(txt, (20, y))
            y += 28

        # Big direction label
        dir_txt = font_big.render(direction, True, dir_col)
        dx = 20
        screen.blit(dir_txt, (dx, y + 10))

        # Angle indicator
        ang_txt = font.render(f"Angle: {angle:+.1f}°", True, TEXT_C)
        screen.blit(ang_txt, (20, y))

        # ── Line Chart (right side) ─────────────────────────────────
        chart_x = 620
        chart_y = 40
        chart_w = 550
        chart_h = 520

        # Chart background
        pygame.draw.rect(screen, CHART_BG, (chart_x, chart_y, chart_w, chart_h))
        pygame.draw.rect(screen, CHART_GRID, (chart_x, chart_y, chart_w, chart_h), 1)

        # Chart title
        title_txt = font.render("Micro-Movement (avg mg/sec)", True, TEXT_C)
        screen.blit(title_txt, (chart_x + 10, chart_y - 30))

        # Dynamic Y-axis: scale to fit the data with some headroom
        if chart_data:
            data_max = max(max(chart_data), THRESHOLD_MG)
            y_max = max(10, math.ceil(data_max * 1.3 / 10) * 10)  # round up to nearest 10 with 30% headroom
        else:
            y_max = max(10, math.ceil(THRESHOLD_MG * 1.3 / 10) * 10)

        # Horizontal grid lines + Y-axis labels
        for i in range(5):
            gy = chart_y + int(chart_h * i / 4)
            pygame.draw.line(screen, CHART_GRID, (chart_x, gy), (chart_x + chart_w, gy), 1)
            val = y_max * (1 - i / 4)
            lbl = font.render(f"{val:.0f} mg", True, (120, 120, 120))
            screen.blit(lbl, (chart_x - lbl.get_width() - 5, gy - 10))

        # Threshold line
        thresh_py = chart_y + chart_h - int((THRESHOLD_MG / y_max) * chart_h)
        thresh_py = max(chart_y, min(chart_y + chart_h, thresh_py))
        pygame.draw.line(screen, THRESHOLD_C, (chart_x, thresh_py), (chart_x + chart_w, thresh_py), 2)
        thresh_lbl = font.render(f"Threshold: {THRESHOLD_MG:.0f} mg", True, THRESHOLD_C)
        screen.blit(thresh_lbl, (chart_x + 5, thresh_py - 22))

        # Draw the line if we have at least 2 data points
        if len(chart_data) >= 2:
            n = len(chart_data)
            x_step = chart_w / max(n - 1, 1)
            pts = []
            for i, val in enumerate(chart_data):
                px = chart_x + int(i * x_step)
                py = chart_y + chart_h - int((val / y_max) * chart_h)
                py = max(chart_y, min(chart_y + chart_h, py))
                pts.append((px, py))

            # Draw segments: red when above threshold, normal when below
            for i in range(len(pts) - 1):
                above = chart_data[i] > THRESHOLD_MG or chart_data[i + 1] > THRESHOLD_MG
                color = CHART_WARN if above else CHART_LINE
                pygame.draw.line(screen, color, pts[i], pts[i + 1], 2)

            # Draw dots on each data point
            for i, pt in enumerate(pts):
                color = CHART_WARN if chart_data[i] > THRESHOLD_MG else CHART_LINE
                pygame.draw.circle(screen, color, pt, 3)

        # X-axis time label
        elapsed = len(chart_data) * CHART_INTERVAL
        time_txt = font.render(f"Time: {elapsed:.1f}s", True, (120, 120, 120))
        screen.blit(time_txt, (chart_x + chart_w - time_txt.get_width() - 5, chart_y + chart_h + 5))

        # ── Start / Stop button ──────────────────────────────────────
        btn_color = BTN_STOP_C if recording else BTN_C
        pygame.draw.rect(screen, btn_color, btn_rect, border_radius=8)
        btn_label = "Stop" if recording else "Start"
        btn_txt = font_big.render(btn_label, True, BTN_TEXT_C)
        screen.blit(btn_txt, (btn_rect.centerx - btn_txt.get_width() // 2,
                              btn_rect.centery - btn_txt.get_height() // 2))

        pygame.display.flip()
        clock.tick(60)

    ser.close()
    pygame.quit()


if __name__ == "__main__":
    main()
