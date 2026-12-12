# DESIGN_SPEC — <project_name>

| Field | Value |
|---|---|
| Spec version | v1.0 |
| Status | DRAFT → LOCKED (on user confirmation) |
| Date | YYYY-MM-DD |
| Mode | auto (run Stages 1–7) / step (pause after each stage) |

Source legend: `USER` = given by user, `DEFAULT` = agent default, `DERIVED` = computed from other fields.

## 1. Purpose & Environment
| Requirement | Value | Source |
|---|---|---|
| Primary task | | |
| Indoor / outdoor | | |
| Dust / moisture (IP) | | |
| Workspace envelope (mm) | | |
| Operating temperature | | |

## 2. Performance
| Requirement | Value | Source |
|---|---|---|
| DOF / joint list | | |
| Reach / dimensions | | |
| Payload @ max reach | | |
| Joint speed / cycle time | | |
| Accuracy / repeatability | | |
| Duty cycle | | |

## 3. Power & Autonomy
| Requirement | Value | Source |
|---|---|---|
| Supply (AC/DC, V) or battery | | |
| Runtime (if battery) | | |
| Control mode | pre-programmed / teleop / autonomous | |
| Sensors / vision | | |
| ROS 2 | yes / no / later | |

## 4. Manufacturing & Budget
| Requirement | Value | Source |
|---|---|---|
| Printer + build volume | | |
| Materials | | |
| COTS vs custom PCB | | |
| Quantity | | |
| Budget | | |

## 5. Safety requirements
- E-stop: hardware, cuts motor power
- Soft limits + homing on every joint
- 

## 6. Acceptance criteria
- [ ] 
- [ ] 

## 7. Out of scope
- 

## Change log
| Version | Date | Change | Stages affected |
|---|---|---|---|
| v1.0 | | Initial lock | — |
