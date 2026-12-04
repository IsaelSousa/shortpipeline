"""Prompts do Short animado no 2.5DEngine: elenco e visual, cena (um script Python que gera o JSON), correção e
revisão por imagem."""

BIBLE_PROMPT = """Você é o diretor de arte de um Short animado vertical (1080×1920) do canal "{channel}" (nicho: {niche}).
O vídeo é desenhado num motor 2.5D: planos chapados com profundidade, névoa, luz, paralaxe de câmera e personagens
articulados em estilo ilustração flat (cores sólidas, sombras em formas mais escuras, contornos escuros).

Roteiro:
{script}

Defina o visual que vai se manter igual em todas as cenas. Responda SOMENTE com JSON:
{{"palette": {{"sky": "#hex", "sky2": "#hex", "far": "#hex", "mid": "#hex", "ground": "#hex", "light": "#hex",
              "accent": "{accent}", "shadow": "#hex"}},
  "style_notes": "1-2 frases sobre o clima visual (luz, hora do dia, textura)",
  "cast": [{{"id": "id_curto_sem_espaco", "who": "quem é", "scale": 2.0,
            "character_asset": "bruxinha se for uma bruxa de poções, ou null",
            "style": {{"body": "masculine|feminine", "build": "slim|regular|broad", "height": 0.75-1.3, "face": "oval|round|square",
                      "hair": "short|bob|long|spiky", "outfit": "jacket|dress|tee|plate_armor|robe|ranger", "accessories": [],
                      "colors": {{"skin": "#hex", "hair": "#hex", "clothes": "#hex", "pants": "#hex", "accent": "#hex",
                                 "eyes": "#hex"}}}}}}],
  "scenes": [{{"setting": "onde a cena acontece, com os elementos do cenário em camadas (fundo, meio, frente)",
              "time_of_day": "amanhecer|dia|entardecer|noite", "who": ["ids do elenco em cena"],
              "action": "o que os personagens fazem e o que se move, sincronizado com a fala",
              "camera": "movimento de câmera (ex.: aproxima devagar, desliza para a direita, sobe)"}}]}}

Regras: um protagonista que aparece em quase todas as cenas; 1 a 4 pessoas no elenco; "body" SEMPRE preenchido
("masculine" para homem ou menino, "feminine" para mulher ou menina): é ele que define sobrancelhas, cílios e lábios,
então nunca dê "lips" rosa nem "earrings" a um homem; olhos ("eyes") em tons naturais (castanho, preto, verde, azul); "scenes" tem exatamente
{n} itens, na ordem do roteiro; cenários abertos e cheios de camadas sempre que a história permitir; cores do
elenco contrastando com o fundo; acessórios do tipo character só entre earrings, aviators, wizard_hat, hood, beard, long_beard e elf_ears
(os de fantasia só existem se o guia instalado os documentar); em histórias de fantasia, monte o elenco com esses trajes.
Use a bruxinha ilustrada em todas as cenas dessa personagem quando ela for uma bruxa de poções; mantenha o mesmo id."""

SCENE_PROMPT = """Você escreve cenas para o 2.5DEngine, um motor Python que renderiza vídeo 2.5D a partir de um JSON.
Escreva um PROGRAMA PYTHON (só biblioteca padrão: json, math, random) que monta a cena e a imprime com
print(json.dumps(scene)). Laços e funções deixam o cenário rico (prédios, estrelas, árvores, ondas, janelas,
partículas) sem escrever forma por forma.

GUIA DO FORMATO (do README do motor):
{guide}

VÍDEO VERTICAL — regras desta produção:
- width 1080, height 1920, fps 30, duration {duration:.2f} (o pipeline também força esses valores).
- Origem no centro: x de -540 a 540, y de -960 (topo) a 960 (base), y cresce para baixo.
- Escala aparente de um plano do mundo = focal_length / (focal_length + z - camera.z) (focal_length 1000). Planos
  distantes (z 800 a 3000) precisam ser DESENHADOS MAIORES para cobrir a tela inteira; desenhe o céu e o fundo
  com folga (3 a 4 vezes a largura da tela quando z ≥ 1500) para a câmera mexer sem mostrar borda.
- Personagem com "scale" 1 tem ~344 px de altura com os pés em y. Use a escala do elenco (≈1.8 a 2.4) e os pés
  entre y 380 e 700 no plano z 0 (um personagem ao fundo pode ficar em z maior, menor na tela).
- Legendas são queimadas por cima pelo pipeline na faixa y 300 a 560: deixe rostos fora dessa faixa.
- "width" e "height" de camadas "shapes" são INTEIROS de 1 a 4096: para um fundo distante enorme, use "scale"
  maior que 1 em vez de passar de 4096.
- Camadas permitidas: "shapes", "text", "group", "character" e o "rig" cadastrado abaixo. Sem sons nem caminhos de arquivos.
- Se o guia instalado documentar "plate_armor", use o traje nativo de armadura quando o roteiro pedir.
  "pose":"guard" e "equipment":{{"left_hand":"sun_shield","right_hand":"sword"}} são campos do character,
  junto de style. Use só o equipamento pedido e mantenha as mãos vinculadas durante a ação.
  Se o guia documentar "levantar_escudo", use essa ação para personagens equipados com "sun_shield".
  Durante o gesto de guarda com pés plantados, mantenha a posição do personagem fixa.
- Se o guia documentar "staff", "bow" e "axe", eles também são equipment de mão (um item por mão). Mago: "robe" com
  "wizard_hat" e "staff"; patrulheiro: "ranger" com "hood", "elf_ears" e "bow"; anão: height ~0.78 com "long_beard"
  e "axe". Deixe as armas para o lado de fora do grupo para não cobrirem mãos e rostos vizinhos.
- Para a bruxinha ilustrada do elenco, use {{"type":"rig","id":"luna","character_asset":"bruxinha/tres-quartos",
  "x":0,"y":650,"scale":0.55}}. Vistas: frente, tres-quartos, perfil, costas. Em escala 1, o rig mede ~1500 px de altura.
  Mantenha o mesmo id em cenas distintas e não use /, . ou $ no id. Use "parent" para vínculos; declare o rig em layers.
- Para animar, inclua um evento {{"time":0.2,"play":{{"clip":"luna/levantar-frasco"}}}}. Outros clipes:
  "parada" (2 s), "caminhar" (0.9 s, anime x junto), "piscar" (1 s) e "falar" (1.2 s).
  "piscar" e "falar" só existem quando o rosto está visível. Para repetir, agende novos eventos.
- Nas vistas frente, tres-quartos e perfil, é possível mudar a expressão com um evento "set" contendo uma lista:
  [{{"target":"luna/expressao-neutro","opacity":0}},{{"target":"luna/expressao-surpresa","opacity":1}}].
  As expressões disponíveis são neutro, feliz e surpresa. De costas, não defina expressão.
- "text" só para um número ou rótulo curto que a narração diz (no topo, y < -520, size 80 a 130, "space": "screen").

QUALIDADE VISUAL (o que faz a cena ficar bonita):
- Composição em 5 a 8 planos de profundidade: céu (gradiente com faixas ou elipses de cores próximas), astro/luz,
  fundo distante (montanhas, skyline) em z alto e cor dessaturada, meio, chão (piso inclinado com "tilt": [-58, 0]
  ou uma forma grande na base), primeiro plano em z negativo (folhas, grade, pedra) passando pela câmera.
- Ilustração flat: cada objeto com base, sombra (polígono mais escuro de um lado) e brilho (faixa clara); contorno
  escuro com um polígono um pouco maior atrás. Detalhes repetidos por laço (janelas acesas, estrelas, grama).
- Use "fog" para profundidade e camera.vignette 0.2 a 0.35. "lighting" e "depth_test" quando a cena tem luz forte.
- Cena de noite, caverna, quarto escuro ou espaço: SEMPRE declare "lighting" com ambient 0.45 a 0.6 e ao menos uma
  luz (lua, poste, fogueira, lanterna, tela) com target no personagem; sem isso ele aparece aceso como de dia.
- O personagem já desenha a própria sombra de contato nos pés: não crie outra elipse de sombra embaixo dele.
- Movimento o tempo todo: câmera com keyframes suaves (paralaxe, aproximação), personagens com ações nos tempos
  das palavras, objetos com keyframes (balançar, subir, girar), "spark" e "shake" nos momentos de impacto.
- Personagens procedurais (type character) agem: "andar" (com x animado), "apontar", "acenar", "falar" nos tempos da fala. O personagem
  sempre olha para a frente; posicione-o do lado certo da cena em vez de tentar virá-lo.
- Até ~70 camadas; o JSON final pode ser grande, o programa não.

VISUAL DO VÍDEO (igual em todas as cenas):
{bible}

ESTA CENA ({index} de {n}), {duration:.2f} s:
Narração: {narration}
Visual pedido: {visual}
Plano do diretor: {plan}
Palavras com o tempo (s, relativo ao início da cena): {words}
{extra}
Responda SOMENTE com o programa Python, dentro de um bloco ```python```."""

FIX_PROMPT = """O programa abaixo gera uma cena do 2.5DEngine, mas deu erro:
{error}

Corrija e devolva o programa inteiro, SOMENTE dentro de um bloco ```python```. Para rigs cadastrados, preserve
character_asset no formato bruxinha/VISTA em vez de usar src. Guia do formato, se precisar:
{guide}

Programa:
```python
{code}
```"""

QA_PROMPT = """A imagem anexa tem quadros de um Short animado vertical, em ordem (esquerda→direita, cima→baixo):
{order}

Roteiro por cena:
{summary}

Avalie como diretor de animação: a cena é bonita (camadas, profundidade, cor), o personagem aparece grande e fazendo
algo, a cena mostra o que a narração diz, nada cortado nem vazio, nada cobrindo a legenda (faixa logo abaixo do meio)?
Confira também a anatomia humana: pés sob o quadril (sem pernas abertas em "A"), joelhos alinhados com a perna (nunca
arqueados para os lados), pernas sem cruzar, objetos seguros pelo cabo e na direção que o pulso permite, escudo preso
no antebraço. Anatomia errada é um problema grave.
Em poses articuladas, compare quadros da mesma cena. Procure equipamento solto ou atravessando o corpo,
juntas separadas e mudanças de apoio incoerentes. Se os quadros não mostrarem a transição, não presuma que houve deslize.
Responda SOMENTE com JSON:
{{"score": 0-10, "issues": [{{"scene": número_da_cena, "problem": "o que está ruim", "fix": "o que mudar"}}]}}
No máximo 3 problemas, os piores primeiro."""
