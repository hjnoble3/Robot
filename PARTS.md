# Parts guide: what a small walking robot is made of

A primer on the kinds of parts, what the numbers on a datasheet mean, and how each choice shows up in the
simulation. Figures are typical ranges to show the scale of things. **Check the datasheet of the exact part
before buying**; models and prices change.

## 1. The five systems

| System | Job | Typical parts |
|---|---|---|
| Actuators | Move the joints | Servos |
| Power | Feed everything | Battery, protection, voltage converters |
| Brain | Run the walking policy and higher-level behaviour | Microcontroller and/or small computer |
| Senses | Tell the brain what is happening | IMU, servo feedback, foot switches, camera |
| Body | Hold it together | 3D-printed or cut frame, bearings, screws, wiring |

For a walking robot the actuators dominate cost, weight and capability. Choose them first.

## 2. Servos

A servo is a motor, a gearbox, a position sensor and a small controller in one box. You tell it an angle; it
goes there and holds.

### Kinds

| Kind | How you talk to it | Tells you its position? | Rough price each | Good for |
|---|---|---|---|---|
| Hobby PWM servo (e.g. MG996R class) | One signal wire per servo | No | 5-15 USD | Antennas, head, toys. Not legs of a learning-based walker. |
| Serial bus "smart" servo (e.g. Feetech STS/SCS, Hiwonder) | One shared data cable, daisy-chained | Yes: angle, speed, load, temperature | 15-40 USD | Budget walking robots. The Open Duck Mini uses Feetech STS3215. |
| Dynamixel (Robotis) | Shared data cable, daisy-chained | Yes, with better accuracy and control modes | 25-300+ USD | Research robots; reliable, well documented, costly. |
| Brushless "quasi direct drive" actuator | CAN bus | Yes, including real torque | 100-500+ USD | Running and jumping robots. Fast, strong, can absorb impacts. Needs higher voltage and more electronics. |

A walking policy needs to know every joint angle 50 times a second, so **feedback is not optional**. That rules
out plain hobby servos for the legs.

### Reading a servo datasheet

| Number | Meaning | Watch out for |
|---|---|---|
| Stall torque | The most twisting force it can make, at zero speed, briefly | Advertised in kg·cm. Divide by about 10.2 for N·m (20 kg·cm is about 2 N·m). It cannot be held for long: the motor overheats. |
| Rated / continuous torque | What it can hold all day | Often not stated. As a rule of thumb, a quarter to a third of stall. |
| No-load speed | How fast it turns with nothing attached | Given as seconds per 60 degrees or RPM. 0.2 s/60° is about 5.2 rad/s, or 50 RPM. Real speed under load is lower. |
| Voltage | What it must be fed | The same servo is stronger and faster at higher voltage. Sets your battery choice. |
| Stall current | Current drawn at stall torque | Sizes the battery and wiring. Ten servos stalling together can pull tens of amps. |
| Gear material | Plastic, metal, or steel | Walking robots fall. Use metal gears in the legs. |
| Backlash | Free play in the gears | Makes the robot wobble and makes simulation less accurate. Cheaper servos have more. |
| Weight | | Leg servos are carried by other leg servos, so weight low on the leg costs the most. |

Torque and speed trade against each other: a gearbox that doubles torque halves speed. "Strong and fast" means a
bigger motor, more voltage, or a more expensive servo.

### In the simulation

`[servo]` in `duck_params.toml` holds the servo's numbers; `[servo_knee]` overrides them for the knees only.

| Setting | Datasheet source |
|---|---|
| `torque_limit` [N·m] | Stall torque at your voltage. Use a lower figure to leave margin. |
| `speed_limit` [rad/s] | No-load speed at your voltage |
| `stiffness`, `damping` | How firmly the servo's own controller holds position. Best measured on a real servo. |
| `armature`, `friction` | Inertia and drag of the motor and gears. Best measured; otherwise keep the STS3215 values as a starting guess. |

The capability test reports how often each joint is at its torque or speed limit. That is how the simulation
tells you a servo is too small.

## 3. Batteries

### Kinds

| Kind | Volts per cell | Strengths | Weaknesses |
|---|---|---|---|
| LiPo (lithium polymer) pouch pack | 3.7 nominal (4.2 full, about 3.3 empty) | Light, delivers very high current | Fire risk if punctured, over-charged or over-discharged. Needs a proper charger and care. |
| Li-ion cylindrical cells (18650, 21700) | 3.6-3.7 nominal | Most energy per gram, robust metal can, long life | Lower peak current than LiPo; packs need a protection board |
| LiFePO4 | 3.2 nominal | Very safe, very long life | Heavier for the same energy |
| NiMH | 1.2 | Simple, safe | Heavy, low current. Largely obsolete for this. |
| USB power bank | 5 V output | Easy way to power a small computer | Cannot power leg servos |

Packs are described as **"2S", "3S"**, etc.: the number of cells in series. 2S is about 7.4 V, 3S about 11.1 V.

### Reading a battery label

| Number | Meaning |
|---|---|
| Voltage (V) or cell count (S) | Must match what the servos accept |
| Capacity (mAh or Ah) | How much charge it holds |
| Energy (Wh) | Volts x amp-hours. The honest measure of "how much battery". |
| C rating | Maximum safe current as a multiple of capacity. 2 Ah at 20C can deliver 40 A. |
| Weight | Roughly 5-7 g per Wh for LiPo and Li-ion |

**Runtime estimate:** runtime (hours) = battery energy (Wh) / average power (W). A 2 kg walker with ten small
servos, a small computer and a camera might average 15-30 W while walking, so a 3S 2200 mAh pack (about 24 Wh,
about 180 g) gives very roughly an hour. More runtime means more weight, which means more power: it does not
scale evenly.

### What goes with the battery

- **Protection (BMS) or low-voltage cutoff:** stops the cells being drained too far, which ruins them.
- **Fuse or breaker:** a stalled robot can draw enough current to burn wiring.
- **Step-down converter ("buck" or "BEC"):** turns battery voltage into a steady 5 V for the computer.
  Servo current spikes cause voltage dips that reset computers, so give the computer its own converter.
- **Main switch**, and a charger made for the battery chemistry.

### In the simulation

The battery is weight and where that weight sits. The payload trial in the capability test is the stand-in
today; a parametric robot (design topic 5) will place it properly. Voltage sag and heating are not simulated.

## 4. Brains

| Kind | Examples | Can do | Cannot do | Weight / power |
|---|---|---|---|---|
| Microcontroller | ESP32, Teensy, Arduino-class | Talk to servos and sensors with precise timing; ESP32 has WiFi and Bluetooth | Run camera vision | A few grams, well under 1 W |
| Small Linux computer | Raspberry Pi Zero 2 W, Raspberry Pi 4/5 | All of the above, plus run the walking policy comfortably, stream a camera, simple vision | Heavy vision models at speed | 10-50 g, 1-8 W |
| Edge AI computer | NVIDIA Jetson Orin Nano class | Real-time vision (detect and track a person), mapping | | 150-250 g with cooling, 7-25 W |
| Your laptop, over WiFi | | Anything, including large vision models | Be on the robot | 0 g on the robot |

The walking policy itself is tiny: a few small matrix multiplications 50 times a second. The original
Open Duck Mini runs it on a Raspberry Pi Zero 2 W. Vision is what needs real computing power.

## 5. Can the robot run over WiFi with no on-board computer?

**Partly, and it is a good plan for a cheap first build.** Split the brain in two:

| Layer | Runs | Speed needed | Tolerates WiFi delay? |
|---|---|---|---|
| Balance and walking (the trained policy) | **On the robot** | 50 times a second, every time | No. A delayed or dropped packet for a tenth of a second can mean a fall. |
| Seeing, following, deciding where to go and where to look | **On the laptop, over WiFi** | A few times a second is enough | Yes. A late "turn left a bit" just means turning slightly late. |

So the robot still needs a small brain on board, but only a cheap, light one (a Pi Zero 2 W class board, or
possibly an ESP32). It streams the camera to the laptop; the laptop runs the vision and sends back simple
commands: walk this fast, turn this much, look there. That is exactly the interface the walking policy is
already trained with.

What you gain: no Jetson to buy, carry or power. Less weight on knees that are already near their limit.

What you give up:

- **Range.** The robot only works where the WiFi reaches. Outdoors you would need a phone hotspot or to carry
  the laptop.
- **Independence.** If the link drops, the robot should stop and stand, which needs to be built in.
- **Video delay.** Camera frames arrive 100-300 ms late. Fine for following at walking pace; a limit for
  anything fast.

Putting the walking policy itself on the laptop is possible in a lab with a cable, and is sometimes done
for first tests, but over WiFi it is the wrong side of the split.

**In the simulation** this can be tested before buying anything: add a delay and occasional dropped commands
between the "laptop" layer and the walker and see how following degrades.

## 6. Senses

| Sensor | What it gives | Typical part | Needed? |
|---|---|---|---|
| IMU | Tilt and rotation rate of the body | BNO055 / BNO085 (fused output), MPU6050-class (raw, cheaper) | Yes |
| Servo feedback | Joint angles and speeds | Built into bus servos | Yes |
| Foot switch | Whether each foot is on the ground | Microswitch or pressure pad | Optional on flat ground; expected to help on rough ground |
| Foot load cell | How much weight is on each foot | Small load cell + amplifier | Optional; no clear gain measured so far |
| Camera | Pictures; seeing people and obstacles | Raspberry Pi camera, USB webcam, ESP32-CAM | Yes, for following and photos |
| Distance sensor | Range to obstacles | Single-point time-of-flight sensor | Optional helper for avoiding things |
| Multi-zone distance sensor | A coarse grid of distances (8x8), enough to see a step or ramp ahead | VL53L5CX-class time-of-flight sensor: a few grams, roughly 10-25 USD, read over I2C by a small board | Planned, for stepping over things by sight |
| Depth camera | A detailed distance image | Intel RealSense, Luxonis OAK-D class: 60-100+ g, 150+ USD, needs a real computer | Not planned for version 1 |
| Battery monitor | Voltage and current | INA219-class board | Recommended |

Where the IMU sits matters: mount it rigidly on the body, near the centre, and tell the simulation the same
place.

## 7. Body

- **3D printing (PLA, PETG):** the normal choice. PLA is stiff and easy; PETG survives falls better.
  Parts must fit the printer's build volume, which limits body and leg size.
- **Bearings** at joints that carry load on the side opposite the servo, so the servo shaft is not the only
  support.
- **Wiring:** bus servos daisy-chain, which keeps leg wiring to one cable. Leave slack at joints.
- **Weight budget:** add up every part before printing. The simulation needs the same total and roughly where
  the heavy parts sit.

## 8. How the choices connect

```
servo torque + speed  --->  how heavy and how fast the robot can be
servo voltage         --->  battery cell count
total weight          --->  servo torque needed  (a loop: heavier needs stronger, stronger is heavier)
runtime wanted        --->  battery size  --->  weight
vision on board?      --->  computer size --->  weight and power
```

The loop in the middle is why design is done in simulation: change one part, and the capability test shows
whether the rest still copes.

## 9. A reference point: the stock Open Duck Mini v2

Roughly 40 cm tall and 2 kg. Fourteen Feetech STS3215 servos (ten in the legs), a Raspberry Pi Zero 2 W, a
BNO055 IMU, foot switches, and a small LiPo-class battery pack. Verify against the project's own parts list
before ordering: https://github.com/apirrone/Open_Duck_Mini
