# Bruxinha das Poções

No painel do ShortPipeline, abra **Personagens**. O editor usa o 2.5DEngine embutido no projeto (pasta `engine25d/`); `providers.engine25d.path` ou `ENGINE25D_PATH` só servem para testar uma cópia externa. A ficha JSON guarda vista, ação, expressão, intensidade, peças, velocidade de reprodução e enquadramento. Na exportação PNG, escolha o quadro com os controles da prévia. A folha de poses amostra 12 quadros ao longo do clipe inteiro.

A cena `demonstracao.json` usa a bruxinha de costas, em três quartos, de perfil e de frente. Abra a cena no 2.5DEngine ou exporte pelo terminal:

```sh
uv run engine25d render assets/motion/bruxinha/demonstracao.json -o bruxinha.mp4
```

O gerador de Shorts pode usar `{"type":"rig","id":"bruxa","character_asset":"bruxinha/tres-quartos","y":650,"scale":0.55}`. Troque a vista por `frente`, `perfil` ou `costas` e agende os clipes com eventos como `{"time":0.2,"play":{"clip":"bruxa/levantar-frasco"}}`. O catálogo controla quais rigs entram no JSON final. As variantes de peças ficam disponíveis no editor.

As ilustrações estão em PNGs transparentes. Para editar o desenho fonte e regenerar os PNGs e os quatro rigs, execute `python assets/motion/bruxinha/desenhar.py` com Pillow e `rsvg-convert` instalados.
