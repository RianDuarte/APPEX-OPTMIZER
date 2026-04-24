# ⚡ APPEX OPTIMIZER

<div align="center">
  <img src="https://readme-typing-svg.demolab.com?font=Consolas&weight=700&size=24&pause=1200&color=E63946&center=true&vCenter=true&width=700&lines=Windows+Gaming+Optimizer;Desempenho%2C+lat%C3%AAncia+e+controle;Interface+limpa+e+ajustes+revers%C3%ADveis" alt="APPEX Optimizer typing" />

  <p><strong>Otimizador para Windows com foco em jogos, estabilidade e ajustes seguros.</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Windows-10%2F11-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Windows" />
    <img src="https://img.shields.io/badge/PySide6-Qt%20Desktop-41b883?style=for-the-badge" alt="PySide6" />
    <img src="https://img.shields.io/badge/PyInstaller-Build-0C7BDC?style=for-the-badge" alt="PyInstaller" />
  </p>
</div>

---

## Resumo

<table>
  <tr>
    <td width="33%" align="center"><strong>Diagnóstico</strong><br/>Lê hardware e contexto do sistema</td>
    <td width="33%" align="center"><strong>Otimização</strong><br/>Aplica ajustes curtos e reversíveis</td>
    <td width="33%" align="center"><strong>Controle</strong><br/>Modo admin, logs e confirmações</td>
  </tr>
</table>

## Recursos

- Interface principal migrada para Qt/PySide6 com o mesmo conjunto de abas e ações.
- Energia, input, rede, memória e segurança em um único painel.
- Scan de hardware com leitura local quando disponível.
- Ajustes sensíveis com confirmação explícita.
- Reversão para restaurar os padrões do Windows.

## Visual

<table>
  <tr>
    <td width="50%" align="center"><strong>Painel principal</strong><br/>Adicione aqui uma captura da tela inicial.</td>
    <td width="50%" align="center"><strong>Página de otimização</strong><br/>Adicione aqui uma captura do fluxo de ajustes.</td>
  </tr>
</table>

## Download

- <a href="releases/latest"><strong>Baixar a versão compilada</strong></a>
- <a href="releases"><strong>Ver todas as releases</strong></a>
- Compile localmente com `BUILD.bat` se quiser gerar seu próprio executável.

## Uso rápido

1. Abra o app como administrador.
2. Faça o scan de hardware.
3. Revise os módulos e aplique o que quiser.
4. Use a reversão quando necessário.

Se quiser forçar a interface antiga em Tkinter, inicie com `APPEX_USE_TK=1`.

## Gerar o executável

1. Clique com o botão direito em `BUILD.bat`.
2. Escolha **Executar como administrador**.
3. Aguarde a compilação.
4. O executável sairá em `dist\AppexOptimizer.exe`.

## Itens sensíveis

- Desativar Windows Update
- Desativar Isolamento de Núcleo
- Desativar Print Spooler
- Desativar Windows Defender

## Stack

- Python
- Qt / PySide6
- Tkinter (fallback legado)
- PowerShell
- PyInstaller
- WMI / CIM / Performance Counters

## Roadmap

- [ ] Adicionar screenshots reais.
- [ ] Publicar release com `.exe` pronto.
- [ ] Criar GIF curto da interface.
- [ ] Adicionar comparativo antes e depois.

## Observações

- Alguns recursos exigem privilégios de administrador.
- O backend de sensores é opcional.
- Identificadores do Windows ficam em inglês por consistência técnica.

## Licença

Defina a licença antes de publicar o projeto no GitHub.