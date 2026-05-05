using System.Globalization;
using LibreHardwareMonitor.Hardware;

var computer = new Computer
{
    IsCpuEnabled = true,
    IsMotherboardEnabled = true,
    IsGpuEnabled = false,
    IsMemoryEnabled = false,
    IsNetworkEnabled = false,
    IsControllerEnabled = false,
    IsStorageEnabled = false,
};

computer.Open();
Console.WriteLine("__READY__");
Console.Out.Flush();

while (true)
{
    var command = Console.ReadLine();
    if (command is null)
    {
        break;
    }

    command = command.Trim();
    if (command.Length == 0)
    {
        continue;
    }

    if (string.Equals(command, "QUIT", StringComparison.OrdinalIgnoreCase))
    {
        break;
    }

    if (!string.Equals(command, "READ", StringComparison.OrdinalIgnoreCase))
    {
        continue;
    }

    foreach (var hardware in computer.Hardware)
    {
        WriteClockLines(hardware);
    }

    Console.WriteLine("__END__");
    Console.Out.Flush();
}

try
{
    computer.Close();
}
catch
{
}

static void WriteClockLines(IHardware hardware)
{
    try
    {
        hardware.Update();
    }
    catch
    {
    }

    foreach (var sensor in hardware.Sensors)
    {
        try
        {
            if (sensor.SensorType != SensorType.Clock)
            {
                continue;
            }

            if (!TryClassifyClockName(sensor.Name, out var kind, out var index))
            {
                continue;
            }

            var value = sensor.Value;
            if (value is null || value <= 0)
            {
                continue;
            }

            var group = hardware.Name ?? string.Empty;
            var sensorName = sensor.Name ?? string.Empty;
            Console.WriteLine(FormattableString.Invariant($"{group}|{sensorName}|{kind}|{index}|{value:0.##}"));
        }
        catch
        {
        }
    }

    foreach (var subHardware in hardware.SubHardware)
    {
        WriteClockLines(subHardware);
    }
}

static bool TryClassifyClockName(string? name, out string kind, out int index)
{
    kind = string.Empty;
    index = 9999;

    if (string.IsNullOrWhiteSpace(name))
    {
        return false;
    }

    var text = name.Trim();

    var peMatch = System.Text.RegularExpressions.Regex.Match(text, @"^(P|E)\s*-?\s*Core\s*#\s*(\d+)$", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
    if (peMatch.Success)
    {
        kind = peMatch.Groups[1].Value.ToUpperInvariant();
        index = int.Parse(peMatch.Groups[2].Value, CultureInfo.InvariantCulture);
        return true;
    }

    var normalMatch = System.Text.RegularExpressions.Regex.Match(text, @"^(?:CPU\s*)?Core\s*#\s*(\d+)$", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
    if (normalMatch.Success)
    {
        kind = "NORMAL";
        index = int.Parse(normalMatch.Groups[1].Value, CultureInfo.InvariantCulture);
        return true;
    }

    return false;
}