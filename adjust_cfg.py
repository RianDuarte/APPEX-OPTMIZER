#!/usr/bin/env python3
# Script para ajustar pontos do CFG score

with open('main.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Mapeamento de ajustes: (procurar, substituir)
adjustments = [
    ('if ($powerThrottleOff) { $score += 5 }', 'if ($powerThrottleOff) { $score += 9 }'),
    ('if ($gameDvrOffAdvanced) { $score += 2 }', 'if ($gameDvrOffAdvanced) { $score += 5 }'),
    ('if ($bgAppsOff) { $score += 2 }', 'if ($bgAppsOff) { $score += 4 }'),
    ('if ($notificationsOff) { $score += 2 }', 'if ($notificationsOff) { $score += 3 }'),
    ('if ($aeroShakeOff) { $score += 2 }', 'if ($aeroShakeOff) { $score += 3 }'),
    ('if ($fastStartupOff) { $score += 2 }', 'if ($fastStartupOff) { $score += 3 }'),
    ('if ($spotlightOff) { $score += 2 }', 'if ($spotlightOff) { $score += 3 }'),
]

for old, new in adjustments:
    if old in content:
        content = content.replace(old, new)
        print(f"✅ {old} → {new}")
    else:
        print(f"⚠️ Não encontrado: {old}")

with open('main.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("\n🎉 Pontos ajustados! CFG score deve agora atingir ~100%")
