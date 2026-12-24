//! Mechatronics Studio's Engineering commands: the ENGINEERING ribbon tab's buttons. They open the
//! engineering panels and run their main actions; the app does the work (`mechatronics.rs` in the
//! interface crate) with its engineering engine. A headless session has no panels or engine, so
//! these are refused there and change nothing.
use super::CommandSpec;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// The Engineering commands take no parameters.
#[derive(Debug, Deserialize, JsonSchema)]
#[schemars(deny_unknown_fields)]
pub struct MechParams {}

/// Run in the app; a headless call produces no result.
#[derive(Debug, Serialize, JsonSchema)]
pub struct MechResult {}

const CONTRACT: crate::schema::TypedContract<MechParams> = crate::schema::TypedContract::new();

fn in_app(_s: &mut crate::Session, _p: &serde_json::Value) -> crate::Result<serde_json::Value> {
    Err(crate::EngineError::Other(
        "this Engineering command runs in Mechatronics Studio's window; a headless session has no engineering panels".into(),
    ))
}

macro_rules! mech {
    ($id:literal, $label:literal, $icon:literal, $doc:literal) => {
        CommandSpec::new($id, $label, crate::checked!($id, in_app))
            .any_part()
            .icon($icon)
            .noundo()
            .doc_only()
            .contract(&CONTRACT)
            .output(crate::schema::output_schema_for::<MechResult>)
            .params($doc)
    };
}

pub static COMMANDS: &[CommandSpec] = &[
    mech!("mech.parts", "Parts Library", "ms_parts", "Show the electronics and mechatronics parts library (drag a part into the view)"),
    mech!("mech.wiring", "Wiring", "ms_wiring", "Show or hide the Wiring panel: wire list, connectors, checks"),
    mech!(
        "mech.route_wire",
        "Route Wire",
        "ms_route",
        "Route the wires of the selected wire's connector pair through the faces selected in the view"
    ),
    mech!("mech.wires_3d", "Show 3D Wires", "ms_wires3d", "Draw the routed wires in their colours in the design"),
    mech!("mech.harness_docs", "Harness Documents", "ms_harness_docs", "Write the cut list, BOM, connection diagram and checks"),
    mech!("mech.simulate", "Simulate", "ms_simulate", "Show or hide the Simulate panel: stress analysis of a part"),
    mech!("mech.analyse", "Analyse", "ms_analyse", "Run the stress analysis of the part picked in Simulate"),
    mech!("mech.show_stress", "Show Stress", "ms_stress", "Put the last analysis result in the design as coloured stress bands"),
    mech!("mech.electronics", "Electronics", "ms_electronics", "Show or hide the Electronics panel: boards, rules check, Gerbers, KiCad"),
    mech!("mech.firmware", "Firmware", "ms_firmware", "Show or hide the Firmware panel: build, test, upload, serial monitor"),
    mech!("mech.calculate", "Calculate", "ms_calculate", "Show or hide the Calculate panel: engineering calculations"),
    mech!("mech.project", "Project", "ms_project", "Show or hide the Project panel: requirements, reviews, failure modes, risks, decisions"),
    mech!("mech.motion", "Motion", "ms_motion", "Show or hide the Motion panel: drive joints, check motor torque, export the robot"),
    mech!("mech.torque", "Torque Check", "ms_torque", "Sweep every moving joint under gravity and size its motor"),
    mech!("mech.export_urdf", "Export URDF", "ms_urdf", "Write the assembly as a URDF in a ROS 2 description package"),
    mech!("mech.make", "Make", "ms_make", "Show or hide the Make panel: 3D printing and machining checks, STL/3MF export"),
    mech!("mech.print_check", "Check Print", "ms_print_check", "Check the picked body for the printer: bed fit, filament, time, thin walls"),
    mech!("mech.export_stl", "Export STL", "ms_stl", "Write the picked body as STL laid on its print face"),
];
