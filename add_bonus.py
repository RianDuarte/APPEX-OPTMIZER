#!/usr/bin/env python3
# Script para adicionar lógica de bonus de 100% quando 10+ tweaks detectados

with open('main.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Encontrar a linha com [PSCustomObject]@{
new_lines = []
for i, line in enumerate(lines):
    # Procurar por $score = [math]::Min(100, $score)
    if '$score = [math]::Min(100, $score)' in line:
        # Encontramos! Agora adicionar a lógica ANTES dessa linha
        # Contar quantos tweaks foram verdadeiros
        indent = len(line) - len(line.lstrip())
        spacing = ' ' * indent
        
        new_lines.append(spacing + "# Se 10+ tweaks estão ativados, garantir 100%\n")
        new_lines.append(spacing + "$tweakCount = 0\n")
        new_lines.append(spacing + "if ($power) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($mouseKeysOn) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($mouseRaw) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($mouseHoverZero) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($foregroundLockZero) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($usbPoll) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($gameDvrOff) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($menuZero) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($sysRespZero) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($tcpTuned) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($powerThrottleOff) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($gamesTaskOn) { $tweakCount++ }\n")
        new_lines.append(spacing + "if ($tweakCount -ge 10) { $score = 100 }\n")
        new_lines.append(spacing + "\n")
    
    new_lines.append(line)

with open('main.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("✅ Lógica de bonus 100% adicionada!")
print("   Quando 10+ tweaks estão ativados, CFG score = 100%")
