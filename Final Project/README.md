# WakeFrame

**An interactive wearable prototype for recognizing fatigue-related cues and encouraging study breaks**

Cornell Tech · Interactive Devices (ECE 5413 / INFO 5345 / CS 5424 / DESIGN 5345) · Fall 2026  
Jonathan Sharpy · Gal Alon · Stephen Monahan

<p align="center"><img src="assets/final-glasses.jpg" width="72%" alt="Final green WakeFrame glasses with outward-facing Buttons and Pixels boards and wired connections"></p>
<p align="center"><em>Our December 7 demonstrator: the redesigned modular glasses, head-motion sensor and physical feedback controls.</em></p>

[Watch the Phase 1 functional check-off](https://drive.google.com/file/d/1BwRidHFv3UpU6XCG123uUzHbgnpt5Qw_/view?usp=drive_link) · [Final science fair demonstration](https://drive.google.com/file/d/11SCcchw7IMXEV6LX4ss7mtzmwyh527At/view?usp=drive_link) · [Reproduction guide](REPRODUCE.md) · [Complete project archive](https://drive.google.com/drive/folders/1Habi9ZTcx_WhkPa0n2M6vW1kkn4ry8OW?usp=sharing)

## 1. Motivation and project plan

During long study sessions, it can be difficult to recognize the point at which fatigue begins to interfere with work. We wanted to explore an interactive device that could respond to visible eye closure and head motion, encourage a timely break, and give the user control over how the reminder is delivered. Our goal was not to diagnose fatigue or guarantee alertness. Instead, we designed a stationary study prototype that makes its sensing and feedback loop tangible.

The project originated in Jonathan's individual concept. After forming a team with Gal and Stephen, we pursued two complementary development paths: establish a reliable camera-and-IMU sensing loop using accessible desk hardware (Phase 1), and investigate whether sensing and feedback could be integrated into a more compact wearable (Phase 2). A working Phase 1 would also serve as our fallback if the miniaturized architecture was not ready by the final demonstration.

| Milestone | Plan / outcome |
| --- | --- |
| November 9 | Individual concept development: initial sketches, problem framing, possible sensors and feedback. |
| November 11 | Team formation; parallel exploration of the desk-based and compact architectures. |
| November 16–18 | Scheduled working sessions; mechanical and sensing development. |
| November 30 / week of December 1 | Phase 1 bench measurements and functional check-off; Phase 2 continued integration. |
| December 2–6 | Prioritize the proven Phase 1 architecture for the final demo; redesign the frame and speaker enclosure and add physical controls. |
| December 7 | Structured user tests, live science fair demonstrations and iterative questionnaire improvements. |
| December 14 | Final documentation and reproducibility archive due. |

The timeline above summarizes our project planning and development milestones. The [original November 9 individual concept submission](planning/ORIGINAL_CONCEPT.md) is preserved separately, verbatim. It proposed battery-powered glasses with an onboard camera, an IMU, escalating vibration and beeps, and a custom PCB. These were initial design goals rather than claims about the completed prototype. We retained the eye/head-motion sensing concept and student study context, while moving computation, camera and sound off the frame and introducing independent audio and visual feedback for the final demonstration. The [reproduction guide](REPRODUCE.md) documents the actual final parts list.

[Concept and planning materials](https://drive.google.com/drive/folders/17W3Hr8tFIFU8h-RTLHu2pP2NZkr-7F_E?usp=drive_link) · [Earlier team presentation](https://drive.google.com/file/d/1579C6b75X7HXJYFMTZ_pexfO5B3o52ri/view?usp=drive_link) · [Parts and build guide](REPRODUCE.md)

## 2. From sketches to two prototype architectures

The first sketches considered several locations for a small eye camera, including an outward extension arm, possible battery and controller positions, the added weight of electronics, and a push button for acknowledging an alert. Comfort and the ability to silence feedback were therefore important considerations before the final interaction design was implemented.

<table><tr><td width="50%"><img src="assets/concept-system.jpg" alt="Handwritten front, side and rear views with electronics and comfort considerations"></td><td width="50%"><img src="assets/concept-camera.jpg" alt="Handwritten alternative camera placements"></td></tr><tr><td>Initial system and ergonomic exploration</td><td>Alternative camera placement concepts</td></tr></table>

These are Jonathan's original handwritten iPad sketches. The subsequent CAD exploration, rendered guides and software development used AI-assisted workflows; those later materials are distinct from the original concept sketches.

| | Phase 1: establish the sensing loop | Phase 2: explore compact integration |
| --- | --- | --- |
| Lead work | Jonathan | Gal and Stephen collaboratively |
| Eye sensing | External USB webcam, MediaPipe facial blendshapes | Close-up USB endoscope, local calibrated eye classifier |
| Motion | LSM6DS3TR-C IMU on the frame | XIAO Sense integration and alternate head-tilt algorithms explored; physical end-to-end integration remained unresolved |
| Feedback | External USB speaker; later selectable LEDs and buttons | USB speaker, XIAO status LED and optional buzzer explored |
| Outcome | Functional check-off and refined final demonstrator | Valuable parallel prototype and design lessons; not the final science fair architecture |

## 3. Phase 1: establish functional sensing

Jonathan focused initially on verifying the core interaction: a person closes their eyes or exhibits downward head motion, the Raspberry Pi evaluates the signals, and an audible reminder is generated when the configured conditions are met. Keeping the camera external simplified camera positioning and gave us a usable face view while we developed the IMU and software independently.

The first white frame used modular temples with different mounting geometries. We explored alternative clip clearances, matched pairs, adjustable mounting platforms and a common lensless front. The printed alternatives helped us investigate fit and attachment before moving to dedicated electronic mounts. The IMU was initially held by a strap so its orientation could be adjusted without reprinting the frame.

<table><tr><td width="50%"><img src="assets/white-temples.jpg" alt="White common front and six printed temple alternatives"></td><td width="50%"><img src="assets/white-bench.jpg" alt="White glasses with strapped IMU, wiring and Raspberry Pi"></td></tr><tr><td>Physical fit and mounting exploration</td><td>Original camera/IMU bench setup</td></tr></table>

[White prototype build photographs](https://drive.google.com/drive/folders/1ecH12EUmRqj5wfSMjs0E6JdhhdlbHgiA?usp=drive_link) · [Historical CAD development](https://drive.google.com/drive/folders/1H8f3JCFP2n8_PwtQTjUu_7wloj4sfSjU?usp=sharing) · [Functional check-off video](https://drive.google.com/file/d/1BwRidHFv3UpU6XCG123uUzHbgnpt5Qw_/view?usp=drive_link)

The check-off demonstration documented Phase 1's original sensor-to-speaker loop. The final green version retained this sensing foundation but added a more developed physical interaction experience.

## 4. Phase 2: pursue a compact wearable

In parallel with the Phase 1 sensing experiments, Gal and Stephen developed a more compact form factor. They collaborated on glasses models, a close-up endoscope camera, and integration of a small IMU and feedback electronics. Gal's submitted archive documents an editable STEP model, camera clips, calibrated eye-state software, XIAO firmware and an unused custom PCB. Stephen's submitted wearable kit provides a complementary, more complete mechanical assembly and an alternative camera and motion-alarm implementation. Together, these materials show both the design ambition and the practical integration challenges.

<table><tr><td width="50%"><img src="assets/phase2-cad.jpg" alt="Phase 2 CAD model from Gal's archive"></td><td width="50%"><img src="assets/phase2-yellow.jpg" alt="Printed yellow Phase 2 glasses"></td></tr><tr><td>Compact wearable CAD</td><td>Physical Phase 2 print</td></tr></table>

### 4.1 Compact mechanical design and pocket enclosure

Stephen's wearable kit illustrates how we investigated moving the camera onto the glasses and the processing hardware into a portable enclosure. The assembly includes a right-side near-eye probe receiver with removable clips, a left-temple XIAO Sense pocket with a cover and keys, and a vented pocket enclosure designed to hold a Raspberry Pi 5, cooler, battery bank and active buzzer. The build guide specifies a 5.5 mm probe and an approximately 44 mm modeled lens-to-eye distance, a 162 × 78 × 50 mm pocket case, and separate USB data paths for the camera and microcontroller. It includes two printable plates and documents fit, fabrication and assembly decisions. These specifications guided the development of our compact wearable architecture, although full battery-powered integration remained incomplete.

<p align="center"><img src="assets/phase2-stephen-complete.jpg" width="86%" alt="Stephen's Phase 2 Blender render showing the glasses, cables and pocket Pi enclosure"></p>
<p align="center"><em>Complete compact wearable CAD assembly, from Stephen's build guide (page 1).</em></p>

<table><tr><td width="50%"><img src="assets/phase2-stephen-temple.jpg" alt="CAD detail of the left temple sensor cover and keys"></td><td width="50%"><img src="assets/phase2-stephen-exploded.jpg" alt="Exploded CAD render of the portable enclosure"></td></tr><tr><td>Removable sensor enclosure and mounting details (page 2)</td><td>Exploded portable power and electronics case (page 4)</td></tr></table>

<p align="center"><img src="assets/phase2-stephen-pocket.jpg" width="60%" alt="CAD rendering of the assembled pocket case"></p>
<p align="center"><em>Vented pocket enclosure, from the same guide (page 3).</em></p>

[Editable Blender assembly](phase2/stephen_wearable_kit/Complete-wearable.blend) · [Glasses print plate](phase2/stephen_wearable_kit/01-Glasses.3mf) · [Pocket-case print plate](phase2/stephen_wearable_kit/02-Pocket-case-X1C.3mf) · [Complete build guide](phase2/stephen_wearable_kit/Build-guide.pdf) · [Original Stephen Drive kit](https://drive.google.com/file/d/1ESoNXhxdeKuDy9tBYkEqPkm5msfpk_pk/view?usp=drivesdk)

### 4.2 Camera calibration, sensing and code development

Gal's approach used a Teslong USB endoscope aimed at one eye. The local classifier cropped the eye, resized it to 32 × 24 grayscale, normalized the image and combined intensity with vertical-edge features. It classified frames using open/closed calibration templates. Five calibration rounds with different gaze directions and short-window smoothing were explored. Gal reported 95% open-eye and 85% closed-eye classification on held-out calibration samples from one run.

Stephen's submitted kit includes [a camera demo](phase2/stephen_wearable_kit/software/pi_camera_demo.py) using normalized 24 × 24 grayscale templates and uncertainty rejection, [a motion-alarm module](phase2/stephen_wearable_kit/software/motion_alarm.py) with upright/lowered head-pose calibration and a sustained-tilt detector, and [a XIAO accelerometer sketch](phase2/stephen_wearable_kit/software/HeadImu/HeadImu.ino). The motion module combines a sustained tilt with held eye closure and optionally drives an active buzzer. The kit also supports a separate full-face MediaPipe mode. These files document an explored alternative to our final Phase 1 fusion pipeline, not a proven complete wearable system.

The shared integration handoff describes a separate near-eye calibration workflow. Sharing one FFmpeg capture through a local MJPEG stream resolved a single-viewer conflict; two simultaneous clients and reconnection worked. A successful personal calibration produced live open/closed states and warning/urgent events. The documented progression was:

| Phase 2 calibration attempt | Held-out open-eye score | Held-out closed-eye score | Outcome |
| --- | ---: | ---: | --- |
| Initial attempt (handoff) | 47% | 72% | Rejected |
| Revised crop and prompts (handoff) | 62% | 75% | Rejected |
| Successful personal calibration (handoff) | 93% | 96% | Accepted |
| Gal's separately reported calibration | 95% | 85% | Separate run |

These scores are from different Phase 2 calibration runs and should not be pooled or interpreted as multi-user accuracy, a comparison between teammates, or the performance of the final demonstrator. The handoff source uses a JSON-based IMU bridge, whereas Stephen's kit emits comma-separated acceleration rows; the variants are archived separately and are not interchangeable.

### 4.3 Integration limitations and design decision

Several practical constraints changed our direction:

- Close-up illumination caused glare, and small camera shifts changed the appearance of the eye. Camera weight and mounting stability made repeatable placement difficult.
- Gal's earlier notes describe a XIAO variant without the intended IMU, repurposed as a serial-controlled status LED. In the handoff a XIAO Sense was identified by the Pi, but the serial probe received no data; compilation/upload of the bridge and physical combined-sensor validation were still pending.
- Buzzer logic was tested in simulation in the handoff, but the buzzer remained unwired. The proposed pocket-case power design was not established as a validated battery-operated system.
- The custom KiCad board was not manufactured for the demonstration because of remaining fabrication and debugging time. It is archived as an explored, unused design.
- USB power and speaker-related resets complicated the portable configuration. Reconnect logic and shared capture were useful development improvements. An evaluated pretrained eye detector also did not generalize reliably to the near-eye view, motivating local calibration.

Rather than sacrificing interaction reliability to miniaturization, we decided to refine Phase 1 for the final presentation. Phase 2 established a viable direction for close-up eye sensing, contributed substantial mechanical and software exploration, and exposed important tradeoffs between portability, sensor placement, power and repeatability. It did not complete the full sensor-to-physical-alert integration that we needed for the science fair.

[Gal's Phase 2 CAD render](https://drive.google.com/file/d/1TD6fQbgxCgtRcDHqD7fF8YQlPdFFndZU/view?usp=drive_link) · [Printed prototype photograph](https://drive.google.com/file/d/1DCGxtNJXpbEr-FMqMwmTgSSMBsuroa38/view?usp=drive_link) · [Gal's technical notes](https://drive.google.com/file/d/1QyA_bwCC0rxyG7GcLbAJVH0SxxOkCZim/view?usp=drive_link) · [Gal's full Phase 2 archive](https://drive.google.com/file/d/1B7j11XprKiQ6okhGXrz_3xpzjPcvoa2L/view?usp=drive_link) · [Example demonstration image](https://drive.google.com/file/d/1U6bPTVSiIc7N9YPRMni-b6G-qJm9QraG/view?usp=drive_link) · [December 13 integration handoff](https://drive.google.com/file/d/1enBgtbEV6gFe_-05_GIfihzV8Hw5YjEc/view?usp=drivesdk)

Local archive: [Phase 2 source, CAD and unused PCB](phase2/) · [Stephen's kit and handoff evidence index](phase2/STEPHEN_HANDOFF.md) · [Recovered historical handoff source](phase2/handoff_recovered_source/).

## 5. Refined Phase 1: mechanical design and fabrication

The final iteration was not simply a return to the white prototype. Jonathan redesigned the frame and temples, fabricated the new green assembly, integrated physical controls, and designed a separate Raspberry Pi and speaker dock. The intent was to improve comfort and assembly repeatability while making feedback an interaction the user could initiate or disable.

### 5.1 Green Rainbow frame and SoftCurve temples

The revised frame used a lensless Rainbow front, rounded ear hooks, fixed M3 temple connections, an enclosed IMU mount and dedicated mounting positions for the Arduino Modulino boards. The final build places Buttons toward the front of one temple and Pixels behind it, with the IMU on the opposite temple. The photographs are the reference for the physical build; the historical CAD guide uses left/right part names that may differ from the wearer's orientation. See the [reproduction guide](REPRODUCE.md) before assembling.

<table><tr><td width="50%"><img src="assets/green-prints.jpg" alt="Newly printed green glasses and dock"></td><td width="50%"><img src="assets/green-boards.jpg" alt="Buttons and Pixels boards mounted on green temple"></td></tr><tr><td>Redesigned printed components</td><td>Physical feedback controls and board placement</td></tr><tr><td><img src="assets/green-fasteners.jpg" alt="Green front and temple with screws and nuts"></td><td><img src="assets/softcurve-render.jpg" alt="CAD preview of SoftCurve mechanical design"></td></tr><tr><td>Assembly hardware</td><td>CAD design preview</td></tr></table>

[Green prototype construction photographs](https://drive.google.com/drive/folders/1FZchSmhZ6sxIEV3Y8qqIst9XoKffhwzt?usp=drive_link) · [Final print kit](https://drive.google.com/drive/folders/1hY9U6ZHH8sBegsNVb8smFPTQr8xeLOE3?usp=drive_link) · [Local editable CAD and STL files](hardware/phase1/)

### 5.2 WakeFrame Walkman

We moved the Raspberry Pi and speaker into a desk-based enclosure rather than adding further mass to the glasses. The design consists of a Pi base, a four-corner deck with an angled support and a capsule-shaped speaker shell. The speaker is oriented approximately 45 degrees toward the user, with cable relief and access to the Pi ports. This made the demonstration more cohesive while preserving access for debugging.

<table><tr><td width="33%"><img src="assets/dock-pi.jpg" alt="Raspberry Pi seated in printed base"></td><td width="33%"><img src="assets/dock-speaker.jpg" alt="Speaker and WakeFrame embossed top plate"></td><td width="33%"><img src="assets/dock-wired.jpg" alt="Wired glasses and assembled angled speaker dock"></td></tr><tr><td>Base enclosure</td><td>Speaker and top plate</td><td>Wired assembly</td></tr></table>

[Walkman assembly photographs](https://drive.google.com/drive/folders/1ShyBE1bskHNJRue95-QaMxabkTit7C9B?usp=drive_link) · [Dock CAD and printable parts](hardware/phase1/WakeFrame_Walkman_45/)

The dock also revealed a practical thermal constraint: sustained camera processing could heat the enclosed Pi. We preserved airflow and added software monitoring for the physical LED mode. Further cooling, cable management and mechanical fit remain important improvements.

## 6. Final system architecture and interaction

```mermaid
flowchart TD
  CAM[External USB webcam] --> E[MediaPipe eye-state scores]
  IMU[Frame-mounted LSM6DS3TR-C] --> M[Calibrated head-motion events]
  E --> F[Temporal sensor fusion on Raspberry Pi 5]
  M --> F
  B[Physical A / B / C buttons] --> C[Feedback controls and focus timer]
  F --> P[Feedback priority and selected mode]
  C --> P
  P --> A[USB speaker: audio mode]
  P --> L[Modulino Pixels: LED mode]
  F --> LOG[Derived sensor CSV]
```

The physical prototype uses a Raspberry Pi 5, external USB webcam, LSM6DS3TR-C accelerometer/gyroscope, Arduino Modulino Buttons and Pixels, and a USB speaker. The laptop serves as the SSH terminal and camera support; computation runs on the Pi. Both output modes use the same eye and head-motion logic, but only one feedback channel is selected at a time.

### 6.1 Eye state and head motion

The eye pipeline requests 640 × 480 frames from the external webcam and uses MediaPipe Face Landmarker to obtain left and right blink blendshape scores. Their average is a model score, not a literal percent of eyelid closure. A score at or above 0.50 enters the closed state; a score at or below 0.25 enters the open state. Intermediate values retain the last state. Tracking gaps greater than 0.2 seconds or missing observations interrupt continuous-closure timing. A rolling 30-second closure fraction and observation coverage are logged as exploratory measurements, not validated clinical PERCLOS.

The IMU pipeline targets 50 Hz and calibrates a neutral pose and gyro bias. It estimates forward pitch from acceleration, wraps the angular difference to avoid a discontinuity at ±180 degrees, and smooths short-term motion. A sustained droop candidate uses a 12-degree threshold, a recent change of at least 6 degrees and a 1.5-second duration; a rapid nod candidate uses angular velocity and subsequent recovery. These thresholds are prototype heuristics, not clinical criteria.

### 6.2 Sensor fusion and alerts

| Observed condition | System response |
| --- | --- |
| Normal eye state, no relevant head event | Monitoring; no fatigue reminder |
| Head motion alone | Motion state logged; no automatic rest alert from motion alone |
| Continuous closure of approximately 1 second | Warning, or rest recommendation if a recent qualifying head event is present |
| Continuous closure of approximately 2 seconds | Rest recommendation even without a qualifying head event |
| Confirmed reopening | Rearm after 0.5 seconds of open-eye observations |

The head event window is three seconds. This rule-based fusion gives the system a way to respond sooner when both observations support the reminder. Missing or stale signals are handled explicitly; they are not interpreted as confirmed eye closure.

### 6.3 User-controlled feedback

We introduced a Buttons module and an eight-pixel RGB board to move beyond a one-directional fatigue alert. The physical buttons allow participants to select feedback behavior without typing commands after choosing the initial mode.

| Interaction | Audio mode | LED mode |
| --- | --- | --- |
| A | Mute / unmute | Suppress / enable visual feedback |
| B | Start / cancel five-minute focus timer; spoken status | Green countdown indicator; start / cancel |
| C | Start / cancel festive stretch prompt | Start / cancel red-and-green Candy Cane Chase |
| Warning | Spoken warning | One red pixel |
| Rest | Spoken recommendation | Two red pixels |
| Normal monitoring | Silent | Pixels off |

Fatigue feedback takes priority over optional interactions. The visual prototype limits its output to two dim pixels at a time; the audio mode explicitly clears the Pixels at startup. The physical LED mode monitors supply voltage, active throttling and temperature and disables LED output on a fault. Historical throttling flags are recorded separately, and whole-Pi current readings are diagnostic rather than a validated Qwiic current limit. This is a software safeguard, not independent electrical protection.

[Final software archive](https://drive.google.com/drive/folders/182K6ke3Zlj1vF3sdFwzBDtETQLCOFtwy?usp=drive_link) · [As-tested Python code](software/) · [Final demonstration materials](https://drive.google.com/drive/folders/1eEAikYM9xt9hAQgiQ7-AMDDl-ZExSHye?usp=drive_link)

## 7. Engineering validation and iteration

We tested the eye pipeline, IMU pipeline and fusion behavior separately before integrating the buttons and feedback modes. The earlier bench recordings include standalone head-motion tests and combined camera/IMU sessions. During development, angle wrapping was corrected after a discontinuity in the pitch estimate; neutral calibration was updated accordingly. Later, the LED power-monitor logic was revised to distinguish historical throttling from active faults.

### 7.1 Effect of head-motion information on response time

In one paired simulated-fatigue bench comparison, the logged continuous eye-closure durations at the rest alert were:

| Condition | Eye closure at rest alert |
| --- | ---: |
| Eye closure without recent head-motion event | 2.0162 s |
| Eye closure with recent head-droop event | 1.0082 s |
| Difference | 1.0080 s |

<p align="center"><img src="assets/fusion-latency.svg" width="75%" alt="Comparison of 2.0162 seconds without recent head motion and 1.0082 seconds with recent head motion"></p>

This represents an approximately **50% reduction in observed eye-closure duration before the rest recommendation** in that paired test, consistent with our one-second versus two-second thresholds. It is not a 50% gain in classification accuracy, a measured end-to-end audio latency, or an estimate of performance across a population. We would need a larger annotated evaluation to establish sensitivity, specificity and false-alarm rates.

[Historical engineering recordings and analysis](https://drive.google.com/drive/folders/15Jh5JVD9ZVloHM8IEAdjbCOZ6sViju2Z?usp=drive_link) · [Measurement method and aggregate evidence](testing/README.md)

## 8. Human testing and science fair

Our final evaluation had two complementary components: structured usability testing before the presentation and faster live demonstrations during the December 7 science fair. We invited users to interact with the device, explore its controls and experience the reminder behavior. The structured sessions also offered a post-test Terminal questionnaire. People could choose audio or LED feedback, and some tried both. Testing used simulated cues rather than requiring sleep deprivation.

### 8.1 Demonstration footage

Stephen captured the team's pre-demo and science fair interactions, showing how people used the green glasses, the external camera and speaker system, and the Terminal interface. The original clips are retained separately because of their size. Media links require appropriate permissions. The original participant photographs and participation records are retained separately and can be supplied to the instructor through the restricted evidence workflow described in [testing/INSTRUCTOR_EVIDENCE.md](testing/INSTRUCTOR_EVIDENCE.md). The following cropped detail shows the real testing setup without the participant’s face or readable terminal screen.

<p align="center"><img src="assets/participant-test-desk-detail.jpg" width="55%" alt="Cropped photograph of the green speaker dock and laptop during participant testing"></p>
<p align="center"><em>Detail of the seated user-testing setup; cropped for public documentation.</em></p>

| Stage | Supporting videos |
| --- | --- |
| Functional check-off (white Phase 1) | [Sensor-to-speaker demonstration](https://drive.google.com/file/d/1BwRidHFv3UpU6XCG123uUzHbgnpt5Qw_/view?usp=drive_link) |
| Structured pre-demo testing | [Clip 1653](https://drive.google.com/file/d/1O2gvmDvGJx4jIHDAGDDC9IbS-jvRKwCT/view?usp=drive_link) · [Clip 1654](https://drive.google.com/file/d/1JlfFtoxZNp05fwUUDb-uo8JM1WlBux9-/view?usp=drivesdk) · [Clip 1656](https://drive.google.com/file/d/1VTDFNtnI_I5hiaHMF9xiD8z5BWpZbdgp/view?usp=drivesdk) · [Clip 1657](https://drive.google.com/file/d/1-pWnjaomwCfy3L2EbJWe82rMABLtk1CA/view?usp=drive_link) · [Clip 1658](https://drive.google.com/file/d/1II9wTTF392jNFzdHlZC4gTl9TUhPylgy/view?usp=drive_link) · [Clip 1659](https://drive.google.com/file/d/1QNybNGE5m_vRsaxny2n7LeSpo8beVXis/view?usp=drive_link) |
| December 7 science fair | [Clip 1666](https://drive.google.com/file/d/11SCcchw7IMXEV6LX4ss7mtzmwyh527At/view?usp=drive_link) · [Clip 1668](https://drive.google.com/file/d/183GvtPkZcFuaamsl6iztFwv1AldwL6l-/view?usp=drive_link) |

[Stephen's full photo and video archive](https://drive.google.com/drive/folders/1KgqiB37bkizaAMqpS1QGH83VVdQ_n3Jr?usp=drive_link). Original photographs are also available for authorized instructor review: [1661](https://drive.google.com/file/d/15mkZQJu2lOOAmCVXm-9j4hCvfNZ_UWkl/view?usp=drivesdk), [1662](https://drive.google.com/file/d/1DZW7YDzSAiY4uARL767o-HUObF86NHnX/view?usp=drivesdk), [1663](https://drive.google.com/file/d/1FsGYl_UFIsCeTRuIt5U2lbbVewxlFM58/view?usp=drivesdk), [1664](https://drive.google.com/file/d/1IpN8yvuKF-f9k7Dgup2qrQljJoJeFgEg/view?usp=drivesdk), [1665](https://drive.google.com/file/d/14iL62QmTOdK755RvRNOAMQJZ-GsGxmGK/view?usp=drivesdk), and [1667](https://drive.google.com/file/d/1QwGgIWziyyWlHDUWsCo6ypzp1nz-9BST/view?usp=drivesdk). Identifiable participant media are intended for authorized course review.

### 8.2 Recorded testing evidence

| Measure | Result |
| --- | ---: |
| Active session records | 17 |
| Session records with valid sensor CSVs | 16 |
| Attempted trials | 21 |
| Structurally valid recordings | 20 (17 audio, 3 LED) |
| Valid CSV data rows | 45,218 |
| Completed questionnaires | 4 |
| Valid trials associated with completed questionnaires | 7 |
| Additional demonstration-only valid trials | 13 |

Twenty out of 21 attempted trials had structurally valid CSVs (95.2% recording completeness). One record with missing sensor data and no questionnaire was excluded from recorded-trial analysis. Earlier operator tests were excluded; a recovered second trial and questionnaire were merged into the corresponding existing participant record. We distinguish session counts from unique-person counts. The audit checked file existence, rows, column consistency and process exit status, not ground-truth detector correctness.

### 8.3 Usability questionnaire

<p align="center"><img src="assets/survey-ratings.svg" width="75%" alt="Average ease of use 4.00, button intuitiveness 4.25, perceived helpfulness 4.25 out of 5"></p>

| Question | Preliminary mean (out of 5) |
| --- | ---: |
| Ease of use | 4.00 |
| Button intuitiveness | 4.25 |
| Perceived helpfulness of reminders | 4.25 |

All four respondents selected audio; however, only two of the four tried both modes. One respondent was a project team member. The first questionnaire did not label the scale endpoints clearly, so we revised the prompts to state that 1 was lowest and 5 highest. One response was reverse-coded after operator confirmation of the intended direction, and one original questionnaire was recovered after a session was mistakenly excluded. Two original V1 scale directions remain independently unconfirmed. These limitations and the small sample make the results preliminary; missing demonstration-day questionnaires were not imputed.

The feedback was valuable because it directly connected to our mechanical and interaction decisions:

| User observation | Design implication |
| --- | --- |
| Frame drooping or front-heavy fit | Improve balance, temple geometry and weight distribution. |
| Need for accommodation of existing glasses | Explore alternative clip-on or prescription-compatible forms. |
| Short tether | Improve cable routing, strain relief and movement freedom. |
| Audio clear and engaging, but sometimes loud | Preserve selectable feedback; add user-controlled volume. |
| Festive stretch prompt enjoyable | Explore personalized and less repetitive break reminders. |
| Suggestion for vibration feedback | Evaluate haptics as a third, discreet output mode. |

[Aggregate user-testing evidence](https://drive.google.com/drive/folders/13gbuC_OGg7sepQAyB7rTMDaA4bSyua2J?usp=drive_link) · [Methodology and limitations](testing/README.md). Four completed survey records have matching optional Cornell NetIDs stored separately. The class participation roster, original questionnaires and identifiable media can be supplied to instructors through restricted course channels, subject to the original consent and approved access. They are not published in this public repository. See [instructor evidence notes](testing/INSTRUCTOR_EVIDENCE.md).

## 9. Reflections and future direction

Our experience illustrates why separating the technical proof of concept from form-factor exploration was useful. Phase 1 let us establish the sensing loop early; Phase 2 helped expose the risks of close-up camera positioning, component selection and portable power. The pocket-case and sensor-mount designs show how a portable architecture could evolve, while the calibration retries and distinct serial protocols demonstrate why mechanical and software integration must be validated together. Choosing the reliable architecture for the final demo did not discard those lessons. Instead, it let us focus on interaction design and test a device that people could actually use.

The project also reinforced that a functioning algorithm is only one part of a successful interactive device. Weight distribution, ease of assembly, cable length, feedback volume and user control mattered throughout testing. We would prioritize early physical fit checks, verify exact board variants before ordering, budget electrical power and cooling before enclosure design, and define questionnaire scales and labeled evaluation protocols before the first session.

Future work would address sensor and cable miniaturization, a more balanced frame, improved thermal design, adjustable or haptic feedback and a larger, annotated evaluation spanning lighting conditions and user variation. A driving or medical application is outside the scope of this academic prototype and would require substantial independent validation and safety engineering.

## 10. Reproduce the project and access the archive

The [reproduction guide](REPRODUCE.md) describes the hardware, printable parts, assembly sequence, Pi environment, software entry points, calibration and test protocol. The as-tested source files are retained without rewriting the detection logic. Models and audio binaries require separate provisioning; checksums of the recovered assets are provided to identify the original versions.

| Resource | Location |
| --- | --- |
| Original dated concept | [November 9 submission](planning/ORIGINAL_CONCEPT.md) |
| Phase 1 final and intermediate Python source | [software/](software/) |
| Final CAD and STL kit | [hardware/phase1/](hardware/phase1/) · [Drive print kit](https://drive.google.com/drive/folders/1hY9U6ZHH8sBegsNVb8smFPTQr8xeLOE3?usp=drive_link) |
| Phase 2 code, CAD and unused PCB exploration | [phase2/](phase2/) · [Drive archive](https://drive.google.com/file/d/1B7j11XprKiQ6okhGXrz_3xpzjPcvoa2L/view?usp=drive_link) |
| Stephen’s compact wearable CAD, source and build guide | [Local kit](phase2/stephen_wearable_kit/) · [Drive kit](https://drive.google.com/file/d/1ESoNXhxdeKuDy9tBYkEqPkm5msfpk_pk/view?usp=drivesdk) · [Handoff](https://drive.google.com/file/d/1enBgtbEV6gFe_-05_GIfihzV8Hw5YjEc/view?usp=drivesdk) |
| Historical CAD and assembly guides | [Design archive](https://drive.google.com/drive/folders/1H8f3JCFP2n8_PwtQTjUu_7wloj4sfSjU?usp=sharing) |
| Testing method and aggregate results | [testing/](testing/) |
| Full media and supporting documentation | [Shared Drive](https://drive.google.com/drive/folders/1Habi9ZTcx_WhkPa0n2M6vW1kkn4ry8OW?usp=sharing) |

## 11. Team contributions

- **Jonathan Sharpy:** original concept; Phase 1 camera/IMU experiments, sensor fusion, white-frame and green-frame mechanical iterations, Walkman design and fabrication, physical controls and dual feedback integration, structured testing workflow and final documentation coordination.
- **Gal Alon:** Phase 2 hardware, power and mounting exploration in collaboration with Stephen; compact eye-camera pipeline, local calibration, reconnect logic, XIAO firmware and unused PCB design; supporting CAD and technical documentation.
- **Stephen Monahan:** collaborative Phase 2 modeling and endoscope/IMU integration with Gal; submitted the complete wearable Blender assembly, glasses and pocket-case print plates, detailed build guide, camera demo, motion-alarm module and XIAO acceleration firmware; contributed to the Phase 2 integration handoff and captured photography and video documenting pre-demo human testing and science fair demonstrations.

[Jonathan's archive](https://drive.google.com/drive/folders/1gORJZbgI73tayd1tzietIuiHiQEcFkfE?usp=sharing) · [Gal's archive](https://drive.google.com/drive/folders/1_kj3SQVV_HRQQi2Z9oIfd8MpTAVLEtNo?usp=drive_link) · [Stephen's archive](https://drive.google.com/drive/folders/1KgqiB37bkizaAMqpS1QGH83VVdQ_n3Jr?usp=drive_link)

*WakeFrame is an educational, stationary prototype. It is not a medical device, protective eyewear or a system intended for driving or safety-critical monitoring.*
