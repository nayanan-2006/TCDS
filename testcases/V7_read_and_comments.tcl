/* Exercise read(), logical operators and block comments. */
int arrival;
bool clear;
read(arrival);
clear = true;
if (arrival > 10 && clear) {
  light(SOUTH, GREEN);
  wait(arrival);
} else {
  light(SOUTH, RED);
}
print(arrival);
