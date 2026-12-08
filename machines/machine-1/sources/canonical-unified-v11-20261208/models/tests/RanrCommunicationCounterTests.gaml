model ranr_communication_counter_tests
import "../ranr/Runtime.gaml"
global {
    geometry shape <- rectangle(10,10);
    init {
        ranr_done <- true;
        ranr_message_bytes <- 2147483600.0;
        int payload_bytes <- ranr_kernel_utf8_bytes(["payload"::"EV Việt Nam ⚡"]);
        assert payload_bytes = 17;
        ranr_message_bytes <- ranr_message_bytes + 1024;
        assert ranr_message_bytes = 2147484624.0;
        assert ranr_message_bytes > 0;
        write "RANR_COMMUNICATION_COUNTER_PASS";
    }
}
experiment "communication_counter" type:gui;
