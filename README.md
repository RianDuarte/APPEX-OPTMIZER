# ⚡ APPEX OPTIMIZER

<div align="center">
  <h2>Windows Gaming Optimizer — performance, latência e estabilidade</h2>
  <p><strong>Interface simples para diagnóstico, ajustes seguros e reversíveis em Windows.</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Platform-Windows-0078D4?style=flat-square&logo=windows&logoColor=white" alt="Windows" />
    <img src="https://img.shields.io/badge/GUI-PySide6-41b883?style=flat-square" alt="PySide6" />
    <img src="https://img.shields.io/badge/License-Choose--a--License-lightgrey?style=flat-square" alt="License" />
  </p>

  <!-- Placeholder animated demo (replace with an actual GIF or short video in /assets/images) -->
  <p>
    <img src="assets/images/demo-placeholder.gif" alt="Demo" style="max-width:700px; width:100%; border-radius:8px; box-shadow:0 6px 18px rgba(0,0,0,0.4);" />
  </p>
</div>

---

## Visão geral

APPEX OPTIMIZER é uma ferramenta orientada a jogadores e entusiastas que automatiza um conjunto de ajustes e diagnósticos no Windows com foco em:

- Melhorar FPS e estabilidade da GPU
- Reduzir latência de input e jitter
- Otimizar uso de memória e tempo de boot
- Centralizar ajustes avançados com confirmação e reversão

O aplicativo prioriza ações seguras e oferece avisos claros para opções de risco. Ele combina análise local de hardware com recomendações automatizadas.

## Recursos principais

- Scanner de hardware e telemetria em tempo real
- Recomendações e ações agrupadas por categoria (Sistema, Serviços, Latência, Rede, GPU)
- Criação e aplicação de um Power Plan otimizado (APPEX POWER PLAN)
- Interface moderna em PySide6 com cards, tooltips e área de recomendações
- Reversão de mudanças e logs de operação

---

## Instalação (desenvolvimento)

Recomendado: use uma virtualenv (não commite a `.venv` — já está no `.gitignore`).

1. Clonar o repositório:

```bash
git clone https://github.com/RianDuarte/APPEX-OPTMIZER.git
cd APPEX-OPTMIZER
```

2. Criar e ativar virtualenv:

```powershell
python -m venv .venv
& .venv\Scripts\Activate.ps1
```

3. Instalar dependências:

```powershell
python -m pip install -r requirements.txt
```

4. Executar em modo dev:

```powershell
python main.py
```

> Nota: o aplicativo interage com PowerShell e APIs do Windows — execute com permissões de administrador quando necessário.

---

## Empacotar / Build (Windows)

O projeto inclui um `BUILD.bat` para gerar um executável com PyInstaller. Em geral:

```powershell
# Executar como Administrador
BUILD.bat
```

O arquivo final será colocado em `dist/`.

---

## Uso rápido

1. Abra o aplicativo (executável ou `python main.py`) com privilégios administrativos quando aplicar otimizações.
2. Vá para **HARDWARE** → executar scan.
3. Revise as recomendações em **IA ANALÍTICA**.
4. Em **APLICAR**, selecione os módulos e clique em **APLICAR MARCADOS**.
5. Caso necessário, use **REVERTER** para restaurar o estado anterior.

---

## Segurança e itens sensíveis

Algumas ações são arriscadas (ex.: desativar Windows Update, Defender, isolamento de núcleo). O app sempre pede confirmação explícita para mudanças de risco e lista o impacto antes de aplicar.

Tenha sempre um ponto de restauração do Windows ou backup antes de usar opções de risco.

---

## Contribuição

Contribuições são bem-vindas. Recomendações:

1. Abra uma issue para discutir mudanças grandes.
2. Crie uma branch com `feature/<nome>`.
3. Submeta um pull request focado.

Siga as diretrizes de codificação no repositório e não inclua dependências binárias no histórico (use `.gitignore`).

---

## Desenvolvimento e depuração

- Para rodar ferramentas de lint/test execute `python -m pytest` (se houver testes).
- Para validar scripts PowerShell, use `Invoke-ScriptAnalyzer` localmente.

---

## Licença

Escolha uma licença antes de publicar oficialmente (ex.: MIT, Apache-2.0). Adicione o arquivo `LICENSE` na raiz.

---

Se quiser, eu complemento o README com screenshots reais, GIFs curtos da UI (posso gerar instruções para gravar com OBS) e um `CONTRIBUTING.md` com regras mais detalhadas.
