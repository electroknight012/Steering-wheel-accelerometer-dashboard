# Micro-Movement Detection Approaches

## Approach 1: Absolute Deviation from Baseline (Our First Approach)

### How it works
1. When the system starts, it records where the steering wheel is sitting still. This is called the **baseline**.
2. Every time a new reading comes in, it checks: **how far is the wheel from the baseline?**
3. The further away it is, the higher the score.

### Formula
```
Score = | Current Position - Baseline Position |
```

### Example
- Baseline = 0 (wheel centered)
- You turn right → reading = 500 → Score = 500
- You hold it there → reading = 500 → Score = 500 (still high!)
- You go back to center → reading = 0 → Score = 0

### Strengths
- Very simple to understand and implement
- Works on the Arduino with no complex math
- Good for seeing which direction the wheel is pointing

### Weaknesses
- **False alarms during turns**: If you're going around a curve and holding the wheel to the right, the score stays high even though you're driving fine
- **Misses the pattern**: A fatigued driver making tiny back-and-forth corrections might have a low score if they're correcting near the center
- **Depends on calibration**: If the baseline drifts or was recorded badly, all scores are wrong

---

## Approach 2: Rolling Standard Deviation (Improved Approach)

### How it works
1. It collects a bunch of recent steering wheel readings (for example, the last 10–30 seconds).
2. It calculates the **average** of those readings.
3. Then it looks at how much each individual reading **differs from that average**.
4. The final score is a single number that says: **how much wobble is there?**

### Formula
```
1. Average = sum of all recent readings / number of readings
2. For each reading: difference = (reading - average)²
3. Score = square root of (average of all those differences)
```

In math notation:
```
σ = √( (1/N) × Σ(AXᵢ - AX̄)² )
```

### Example
**Alert driver (smooth steering):**
- Readings: 100, 102, 99, 101, 100
- Average = 100.4
- Differences are tiny (1-2 units)
- σ = ~1.1 → **Low score = alert**

**Fatigued driver (jittery steering):**
- Readings: 100, 120, 85, 115, 90, 125, 80
- Average = 102
- Differences are large (15-25 units)
- σ = ~17.5 → **High score = fatigued**

**Driver in a steady turn (not fatigued):**
- Readings: 500, 501, 499, 500, 502
- Average = 500.4
- Differences are tiny (1-2 units)
- σ = ~1.1 → **Low score = correctly says "fine"**

### Strengths
- Does not depend on a fixed baseline — it uses a moving average
- Ignores steady turns — only cares about wobble
- Catches the back-and-forth correction pattern that indicates fatigue
- Used in real automotive research (similar to SDLP — Standard Deviation of Lane Position)

### Weaknesses
- Slightly more complex to compute
- Needs a window of data before it can give a meaningful score (first few seconds will be inaccurate)

---

## Why Standard Deviation is Better

### 1. It ignores steady turns
The first approach says "the wheel is far from center = bad." But that's not true — you could just be going around a corner. Standard deviation doesn't care where the wheel is. It only cares about **how much it's wobbling**.

### 2. It detects the fatigue pattern
When drivers get tired, they don't just drift in one direction. They drift, then over-correct, then drift again. This back-and-forth "wobble" is exactly what standard deviation measures.

### 3. No calibration needed
The first approach relies on recording a good baseline at the start. If the sensor moves or the car is on a slope, the baseline is wrong and all readings are off. Standard deviation recalculates its own average from recent data, so it adjusts automatically.

### 4. It's backed by research
Automotive safety researchers use **SDLP (Standard Deviation of Lane Position)** as the gold standard for measuring drowsy driving. Our rolling standard deviation of accelerometer data is the closest equivalent we can get with a steering wheel sensor.

### Summary Table

| Scenario                    | Approach 1 (Baseline) | Approach 2 (Std Dev) |
|-----------------------------|----------------------|---------------------|
| Smooth straight driving     | Low (correct ✓)      | Low (correct ✓)     |
| Smooth turn (holding wheel) | High (false alarm ✗) | Low (correct ✓)     |
| Fatigued micro-corrections  | Unreliable (✗)       | High (correct ✓)    |
| Sensor baseline drifts      | All readings wrong (✗)| Unaffected (✓)     |
