# Monster Hunter: World — Trainer (offline)

Trainer em Python para **Monster Hunter: World** (Steam, versão 421810), com janela em
Português/English, 60 opções (57 funcionando) e atalhos de teclado que funcionam dentro do jogo.

> **Use somente OFFLINE.** Não use em sessões online nem com outros jogadores.
> Algumas opções mudam o save (zeni, nível, pesquisa...). Elas podem fazer conquistas da Steam
> contarem. O trainer faz **cópia do save** antes da primeira mudança.

Python trainer for **Monster Hunter: World** (Steam build 421810). PT/EN window,
60 options (53 working), in-game hotkeys. **Offline use only.** The save file is backed up
before any persistent edit.

## Download (mais fácil)

1. Baixe o **`MHW-Trainer.exe`** na página de
   [Releases](https://github.com/ChrisMaskxD/monster-hunter-world-trainer/releases/latest).
   Não precisa instalar Python.
2. Coloque o `.exe` numa pasta só dele, por exemplo `Documentos\MHW-Trainer`. Ele guarda ao lado:
   as imagens da janela, o tema escolhido e as cópias do save.
3. Abra o jogo, carregue o personagem e abra o `MHW-Trainer.exe`. Se aparecer
   "Sem acesso ao jogo", abra como Administrador.
4. Clique numa opção ou use a tecla mostrada ao lado dela.

> **Aviso do Windows / antivírus:** o `.exe` não tem assinatura digital, e o Windows pode
> mostrar "O Windows protegeu o computador". Clique em **Mais informações → Executar assim mesmo**.
> Alguns antivírus marcam qualquer trainer como suspeito. O código está todo aqui no repositório:
> se preferir, rode direto pelo Python (abaixo) ou compile você mesmo. Na página do Release
> está o SHA-256 para conferir se o arquivo é o original.

Na primeira vez, a janela monta o cabeçalho com a arte que a **sua** Steam já guarda no PC.
Essa arte pertence à Capcom e por isso não vai junto com o trainer.

## Rodar pelo código

- Windows 10/11 e Monster Hunter: World da Steam
- [Python 3.12](https://www.python.org/downloads/). Só a biblioteca padrão: não precisa instalar pacotes.

Rode `Abrir Trainer.bat` ou `python gui.py`. Para conferir os endereços sem gravar nada
no jogo: `python checar.py`.

Para gerar o `.exe` você mesmo, rode `powershell -ExecutionPolicy Bypass -File .\compilar.ps1`.
Ele instala o PyInstaller numa pasta separada (`.build`) e cria `dist\MHW-Trainer.exe`.

## O que tem

| Bloco | Exemplos |
|---|---|
| Caçador | vida e stamina infinitas, nitidez máxima, bolsa infinita, mantos sem recarga, um golpe, crítico 100%, editar zeni/pontos/baú, forjar sem materiais |
| Extras e progresso | buffs sem expirar, vida dos monstros, nome e rank, multiplicadores de XP/dano/defesa, Terras Guia, iscas nível 7, coleta infinita |
| Armas | Long Sword, Great Sword, Martelo, Charge Blade, Switch Axe, Gunlance, Arco, Dual Blades, Insect Glaive, Bowguns, Frostcraft |

Temas **Forja** (escuro) e **Pergaminho** (claro), escolhidos no canto da janela.

### Ainda não funcionam

Estas 3 opções aparecem apagadas na janela, com "em breve". Elas ainda **não fazem nada**:

| Tecla | Opção | Por quê |
|---|---|---|
| Ctrl+Num 0 | Nível máximo dos Tailraiders | desligada: só valia no Safari seguinte e não mudava a tela |
| Alt+Num - | Heavy Bowgun: tiro rápido | o script de referência é de uma versão antiga do jogo; falta confirmar o ponto certo |
| Alt+PageUp | Bowguns: ignorar distância | ainda não encontrada |

**Recompensas bônus 10x (Ctrl+F5):** ligue na tela de recompensas, antes de pegar os itens.
A tela continua mostrando ×1, mas o baú recebe 10 vezes mais.

**Todas as recompensas (Ctrl+F4):** ligue antes de terminar a missão (a 1ª busca das tabelas
leva cerca de 30 s). Na tela de recompensas, os itens que não saíram no sorteio são somados
à lista e aparecem na confirmação do "Take All".

**Velocidade do jogo (Num 7):** escolha de 0,1 a 10 no campo ao lado. Ao desligar, volta a 1.

**Not working yet:** Max Tailraiders Level,
Heavy Bowgun Rapid Fire and Bowguns Ignore Range. They show greyed out as "soon".
**Get All Rewards (Ctrl+F4):** turn it on before the quest ends (the first table search takes about 30 s).
Items that were not rolled are added to the list and show up in the "Take All" confirmation.
**Game Speed (Num 7):** pick 0.1 to 10 in the field next to it. Turning it off goes back to 1.
**10x Rewards (Ctrl+F5):** turn it on at the reward screen before taking the items. The screen still shows ×1, but the item box receives 10 times more.

## Segurança

- Antes da primeira mudança no save, o trainer copia o save para a pasta `backup_save_<data>`.
- "Forjar sem requisitos" é a única opção que muda o código do jogo (só na memória). Ao desligar
  a opção ou fechar o trainer no X, os bytes originais voltam. Se o trainer fechar de repente,
  o próximo desfaz o patch ao abrir no mesmo jogo.
- Nada é baixado da internet, e o trainer não roda arquivos de terceiros.

## Arquivos

| Arquivo | Para quê |
|---|---|
| `gui.py` | janela |
| `cheats.py` | as opções (endereços e o que cada uma faz) |
| `trainer.py` | leitura e escrita na memória do jogo (ctypes) |
| `checar.py` | checagem só de leitura |
| `preparar_imagens.ps1` | gera `imagens/` a partir do cache local da Steam (o trainer roda sozinho) |
| `compilar.ps1` | gera o `.exe` com o PyInstaller |
| `recursos/` | ícone próprio do trainer |
| `features.json` | lista antiga de endereços (referência) |

## Créditos

- Endereços de vida e stamina e estruturas base: [HunterPie](https://github.com/HunterPie/HunterPie) (Apache-2.0).
- Algumas opções foram refeitas a partir de tabelas públicas do Cheat Engine (Squall8, Gear2),
  lidas como referência.

Projeto de fã, sem ligação com a Capcom. *Monster Hunter* é marca da Capcom Co., Ltd.

## Licença

MIT. Veja [LICENSE](LICENSE).
