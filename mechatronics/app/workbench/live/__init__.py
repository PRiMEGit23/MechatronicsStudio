"""Live simulation: run a board's firmware against simulated pins in real time.

    python -m workbench.live <program> --board <board.json>

<program> is an Arduino sketch (.ino / .cpp), a MicroPython or CircuitPython script (.py on a
microcontroller) or a Raspberry Pi Python program (.py on a single-board computer, using RPi.GPIO
or gpiozero). <board.json> is the board's entry from the library's indicators.json (its kind, pin
keys, named constants and built-in LED).

The program runs at real speed. Each change it makes comes out on stdout as one JSON line:
    {"t": ms, "ev": "pin", "pin": "13", "v": 1}            digitalWrite / Pin.value / GPIO.output
    {"t": ms, "ev": "pwm", "pin": "9", "v": 0.5}           analogWrite / PWM duty, 0..1
    {"t": ms, "ev": "rgb", "pin": "48", "v": [r, g, b]}    an addressable pixel or RGB LED
    {"t": ms, "ev": "strip", "pin": "6", "v": [[r, g, b], ...]}   a NeoPixel strip's show()
    {"t": ms, "ev": "matrix", "v": [[0..9, ...], ...]}     micro:bit display rows
    {"t": ms, "ev": "serial", "port": "Serial", "text": "..."}
    {"t": ms, "ev": "servo", "pin": "9", "v": 90}, {"ev": "tone", "pin": "8", "v": 440}
    {"ev": "ready", "runtime": "arduino"}, {"ev": "error", "line": 12, "text": "..."}, {"ev": "end"}
and reads on stdin, one JSON object per line:
    {"pin": "2", "v": 0}           the level on an input pin (a button, a sensor output, a wire)
    {"analog": "14", "v": 512}     an analog input, 0..1023 (MicroPython read_u16 scales it)
    {"pulse": "7", "v": 1166}      pulseIn() reading, microseconds (HC-SR04: 58 us per cm)
    {"serial": "text"}             bytes arriving on Serial
    {"stop": true}                 end the program
"""
