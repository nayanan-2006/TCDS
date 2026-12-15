// V2_signal_sequence.tcl
int green_time;
green_time = 25;
light(NORTH, GREEN);
wait(green_time);
light(NORTH, YELLOW);
wait(3);
light(NORTH, RED);
print(green_time);
