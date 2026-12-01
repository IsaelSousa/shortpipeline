# Bruxinha das Poções

No painel do ShortPipeline, abra **Personagens**. O editor usa o Python configurado em `providers.engine25d.path` ou `ENGINE25D_PATH`. A ficha JSON guarda vista, ação, expressão, intensidade, peças, velocidade de reprodução e enquadramento. Na exportação PNG, escolha o quadro com os controles da prévia. A folha de poses amostra 12 quadros ao longo do clipe inteiro.

As ilustrações estão em PNGs transparentes. Para editar o desenho fonte e regenerar os PNGs e os quatro rigs, execute `python assets/motion/bruxinha/desenhar.py` com Pillow e `rsvg-convert` instalados.
