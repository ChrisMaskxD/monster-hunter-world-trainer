"""
Checagem sem escrita: le o jogo aberto e mostra, para cada opcao, se os
enderecos foram achados e o que ela escreveria. NADA e gravado no jogo.

Uso: python checar.py
"""
import sys

import cheats as c

t = c.t


class SoLeitura(t.Game):
    """Igual ao Game, mas guarda as escritas em vez de fazer."""

    def __init__(self):
        super().__init__()
        self.escritas = []

    def write(self, addr, data):
        self.escritas.append((addr, data))
        return True


def fmt(v):
    return "-" if v is None else ("%.1f" % v if isinstance(v, float) else str(v))


def main():
    t.load_windows()
    g = SoLeitura()
    if not g.attach():
        sys.exit("Jogo nao encontrado. Abra o Monster Hunter: World e carregue o personagem.")

    h = c.save_header(g)
    hud = c.chain(g, c.EQ, 0x50, 0x7630, 0x0)
    arma = c.weapon(g)[1]
    nomes_arma = {0: "Great Sword", 1: "Sword & Shield", 2: "Dual Blades", 3: "Long Sword",
                  4: "Hammer", 5: "Hunting Horn", 6: "Lance", 7: "Gunlance", 8: "Switch Axe",
                  9: "Charge Blade", 10: "Insect Glaive", 11: "Bow", 12: "Heavy Bowgun",
                  13: "Light Bowgun"}
    print("Personagem carregado:", "sim" if h else "NAO")
    if h:
        print("  nome %s | zeni %s | pontos %s | vales %s" % (
            c.read_name(g), fmt(c.rd(g, h + 0x94, "int32")), fmt(c.rd(g, h + 0x98, "int32")),
            fmt(c.rd(g, h + c.LUCKY_VOUCHERS, "int32"))))
    if hud:
        print("  vida %s/%s | stamina %s/%s" % (
            fmt(c.rd(g, hud + 0x64, "float")), fmt(c.rd(g, hud + 0x60, "float")),
            fmt(c.rd(g, hud + 0x12C, "float")), fmt(c.rd(g, hud + 0x130, "float"))))
    print("  arma:", nomes_arma.get(arma, "desconhecida (%s)" % arma))
    mons = c.monsters(g)
    print("  monstros grandes no mapa:", len(mons), [(m[0], int(m[1]), int(m[2])) for m in mons])
    print("  partes de monstro achadas:", len(c.monster_parts(g)))
    print()
    print("%-42s %s" % ("Opcao", "Resultado (simulado, nada gravado)"))
    for coluna in c.COLUMNS:
        for spec in coluna:
            efeito, tipo = spec[4], spec[5]
            if efeito is None or efeito is c.show_monsters:
                continue
            g.escritas.clear()
            estado = {"value": 2.0} if spec[1] in c.VALUES else {}
            try:
                efeito(g, estado)
                efeito(g, estado)       # segunda passada, como no trainer
                res = "escreveria %d valor(es)" % len(g.escritas) if g.escritas \
                    else "sem erro; nada a mudar agora"
            except Exception as e:      # noqa: BLE001 - checagem: mostra qualquer erro
                res = "ERRO: %r" % e
            print("%-42s %s" % (spec[3][:42], res))
    print("\nEdicoes (zeni, pontos, bau, nome) usam o mesmo save acima:",
          "OK" if h else "personagem nao carregado")


if __name__ == "__main__":
    main()
