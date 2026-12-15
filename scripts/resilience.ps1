param(
  [ValidateSet("start", "status", "stop", "verify")]
  [string]$Action = "status"
)

wsl -d Ubuntu-24.04 -u lenovo -- "/home/lenovo/projects/resilience/scripts/$Action-resilience.sh"
