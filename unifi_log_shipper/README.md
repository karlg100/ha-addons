# UniFi Log Shipper

Keeps an SSH session open to each UniFi access point and switch, follows its log, and stores every line in the [VictoriaLogs](../victoria_logs) add-on. UniFi devices keep only minutes of log in memory and lose it on reboot; this keeps it for as long as VictoriaLogs does.

See the **Documentation** tab for setup.
