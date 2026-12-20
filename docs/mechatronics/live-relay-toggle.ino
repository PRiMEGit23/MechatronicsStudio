// Live manual test: toggles D7 once a second; wired to a relay module's IN1.
const int RELAY = 7;

void setup() {
  pinMode(RELAY, OUTPUT);
  Serial.begin(9600);
}

void loop() {
  digitalWrite(RELAY, LOW);
  Serial.println("relay on");
  delay(1000);
  digitalWrite(RELAY, HIGH);
  Serial.println("relay off");
  delay(1000);
}
