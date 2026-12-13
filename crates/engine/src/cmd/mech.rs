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
    Err(crate::EngineError::Other("this Engineering command runs in Mechatronics Studio's window; a headless session has no engineering panels".into()))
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
    mech!("mech.parts", "Parts Library", "library", "Show the electronics and mechatronics parts library (drag a part into the view)"),
    mech!("mech.wiring", "Wiring", "path", "Show or hide the Wiring panel: wire list, connectors, checks"),
    mech!("mech.route_wire", "Route Wire", "trace", "Route the wires of the selected wire's connector pair through the faces selected in the view"),
    mech!("mech.wires_3d", "Show 3D Wires", "pipe", "Draw the routed wires in their colours in the design"),
    mech!("mech.harness_docs", "Harness Documents", "drawing_parts_list", "Write the cut list, BOM, connection diagram and checks"),
    mech!("mech.simulate", "Simulate", "iso_analysis", "Show or hide the Simulate panel: stress analysis of a part"),
    mech!("mech.analyse", "Analyse", "compute", "Run the stress analysis of the part picked in Simulate"),
    mech!("mech.show_stress", "Show Stress", "curvature_map", "Put the last analysis result in the design as coloured stress bands"),
    mech!("mech.electronics", "Electronics", "dots", "Show or hide the Electronics panel: boards, rules check, Gerbers, KiCad"),
    mech!("mech.firmware", "Firmware", "text", "Show or hide the Firmware panel: build, test, upload, serial monitor"),
    mech!("mech.calculate", "Calculate", "params", "Show or hide the Calculate panel: engineering calculations"),
    mech!("mech.project", "Project", "checkpoint", "Show or hide the Project panel: requirements, reviews, failure modes, risks, decisions"),
];
