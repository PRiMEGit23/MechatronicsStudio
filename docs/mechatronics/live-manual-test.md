# Live: manual end-to-end test

Checks that placed library boards power up, run firmware, light their LEDs, and drive a module
through a connection. Run with `run-dev.cmd` (release build + staged bundle). About 5 minutes.

## Steps

1. Start the app, press Esc to close Start. Open **Live** from the left rail.
2. In **Parts**, open the folder and drag each board into the view; click **Insert** in the dialog
   (keep "The solid's own name"):
   - Controller boards > Boards > **Arduino Uno R3**
   - Power and switching > Boards > **Relay module 4 channel**
   - Single-board computers > Boards > **Raspberry Pi 4 Model B**
3. In Live, click **Rescan design**. Expect "3 boards with 13 indicator LEDs."
4. Tick **Network connected**, click **Power on**.
   - Uno: state "running", ON lit green, L blinks amber, serial monitor prints `blink 1, 2, ...`.
   - Pi 4: state "running", ACT lit green, Ethernet LEDs (amber, green) lit.
5. Click **Power off**. Under **Connections** set From = Arduino Uno R3 / D7, To = Relay module
   4 channel / IN1, click **Connect**. The table shows the connection.
6. Click the Uno row in **Boards in the design**, **Choose file...** and open
   `docs/mechatronics/live-relay-toggle.ino`. Click **Power on**.
   - Serial monitor alternates `relay on` / `relay off` once a second.
   - The relay's IN1 LED (red, beside the first relay) is lit during `relay on` and dark during
     `relay off` (the input is active low).

## Result (2026-12-20, dev build)

| Check | Result |
|---|---|
| Boards found after Rescan (3 boards, 13 LEDs) | pass |
| Uno ON lit, L blinks, serial output | pass |
| Uno TX flicker | not seen (too fast for screenshots) |
| Pi 4 ACT and Ethernet LEDs with "Network connected" | pass |
| D7 to IN1 connection, survives Rescan | pass |
| Sketch loads and runs, IN1 LED follows D7 | pass |

## Known issues found

- Boards dropped into the view all land at the origin, overlapping (drop point ignored).
- Live does not see newly inserted boards until **Rescan design**.
- Parts search only filters the open folder, not its subfolders.
- Clicking a row in "Boards in the design" did not pick it (the cell text took the click); fixed
  and checked in the app the same day.
- Links and programs are remembered per design, so an Untitled design keeps them across restarts.
- Power on also ticked "Charger plugged in" once; not yet explained.
