<img src="assets/icon.svg" width="64" height="64" alt="">

# 2.5DEngine

Engine Python para criar vídeos 2.5D a partir de cenas JSON. Componha imagens transparentes, textos e formas em planos com profundidade. Anime as camadas e a câmera com keyframes, inspecione quadros em PNG e exporte em MP4, com trilha de áudio opcional.

## Primeira renderização

Requer Python 3.10+ e FFmpeg com `libx264` para exportar vídeo.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .

engine25d frame examples/horizonte.json --time 2.7 -o out/horizonte.png
engine25d render examples/horizonte.json -o out/horizonte.mp4
```

A cena Horizonte tem seis segundos e combina oito planos com profundidade e duas camadas fixas à tela. O movimento lateral da câmera produz paralaxe, e o foco passa do primeiro plano para a cordilheira. As nuvens e os pássaros têm trajetórias próprias. [JSON da demonstração](examples/horizonte.json)

Para incluir uma faixa, acrescente `--audio caminho/da-faixa.wav` ao comando `render`. O áudio começa no primeiro quadro e é ajustado à duração do vídeo, com silêncio se acabar antes. A opção `--crf` controla a qualidade do H.264. O padrão é 20, e valores menores preservam mais detalhe. Use dimensões pares para MP4.

## Crie sua cena

Salve o exemplo abaixo como `cena.json` e passe esse caminho ao comando `render`.

```json
{
  "width": 1280,
  "height": 720,
  "fps": 30,
  "duration": 4,
  "background": "#14233c",
  "camera": {
    "x": [
      {"time": 0, "value": -120, "ease": "ease-in-out"},
      {"time": 4, "value": 120}
    ]
  },
  "layers": [
    {"type": "text", "text": "Longe", "size": 96, "x": -220, "z": 400},
    {"type": "text", "text": "Perto", "size": 96, "x": 220, "z": -250}
  ]
}
```

### Cena e câmera

- `width`, `height` e `fps` têm como padrão `1920`, `1080` e `30`. `duration` é obrigatório e usa segundos. A exportação usa quadros a FPS constante, arredondando a duração para cima quando necessário.
- `background` define a cor da tela, com preto como padrão. `focal_length` define a distância focal em unidades da cena e vale `1000` por padrão.
- `camera` aceita `x`, `y`, `z`, `rotation` e `zoom`. A posição e a rotação começam em `0`, e o zoom começa em `1`. Aumentar `camera.z` aproxima a câmera dos planos. Planos a menos de uma unidade de distância deixam de ser desenhados.
- `camera.focus_z` define a profundidade do plano em foco. `camera.defocus` (0 a 64, padrão 0) define o raio de desfoque em pixels quando a diferença de profundidade equivale a `focal_length`. O raio cresce com a distância até o plano em foco e é limitado a 64 pixels na resolução original.
- `camera.vignette` escurece gradualmente as bordas, de 0 (padrão) a 1. Desfoque e vinheta incidem sobre o mundo. Títulos e outras camadas `screen` são compostos por cima. Os três campos aceitam keyframes e podem ser animados por clipes ligados a `@camera`.
- `fog` é opcional e dá perspectiva atmosférica aos planos do mundo. A mistura com `color` começa em `near` (padrão 0) e atinge `strength` (0 a 1, padrão 1) em `far` (padrão `focal_length`). Essas distâncias são medidas em unidades de profundidade a partir de `camera.z`. A névoa preserva as transparências e as cores das camadas `screen`.
- A origem fica no centro da tela. `x` cresce para a direita, `y` para baixo e rotações positivas são no sentido horário. Um plano em `z: 0` com câmera padrão mantém o tamanho original. Valores de `z` maiores ficam mais distantes. Em profundidades iguais, as camadas que aparecem depois na lista são desenhadas por cima.

### Camadas

Cada camada aceita `x`, `y`, `z`, `rotation` em graus, `scale` e `opacity` de 0 a 1. O centro da camada é o pivô. Posição e rotação usam `0` como padrão, e escala e opacidade usam `1`.

| `type` | Campos |
| --- | --- |
| `image` | `src` aponta para uma imagem, como PNG transparente, JPEG ou WebP. |
| `text` | `text` contém o conteúdo. `size`, `fill`, `align` e `font` são opcionais. A fonte padrão é Noto Sans, e `font` aceita um arquivo TTF ou OTF. Use `align` para alinhar várias linhas com `left`, `center` ou `right`. |
| `shapes` | `width` e `height` definem a área local. `shapes` contém formas com `type` e `fill`. Use `box: [esquerda, topo, direita, base]` para `rectangle` e `ellipse`, ou `points: [[x, y], ...]` para `polygon` e `line`. Linhas aceitam `weight` em pixels. |

Os caminhos de imagens e fontes podem ser relativos ao arquivo JSON. Cores de texto e formas aceitam hexadecimal, inclusive com alfa, como `#ffcc9980`. Defina `"space": "screen"` em uma camada para fixá-la à tela e desenhá-la sobre a cena. A camada de tela conserva os próprios keyframes.

### Planos inclinados e luz

Em camadas de imagem, texto, formas e cenas embutidas, `"tilt": [x, y]` inclina o plano em graus ao redor dos eixos locais, antes de aplicar `rotation`. Um piso pode usar `[-58, 0]` e uma parede lateral `[0, -31]`. A perspectiva varia sobre a superfície.

Ative `"depth_test": true` na raiz da cena para compor planos opacos e translúcidos pela profundidade de cada pixel. Se dois planos inclinados se cruzam, a ordem de mistura muda ao longo da interseção. A ordem por pivô continua sendo o padrão para cenas existentes.

```json
{
  "lighting": {
    "ambient": 0.3,
    "lights": [
      {
        "at": "lanterna.lente",
        "target": "piso.alvo",
        "angle": 22,
        "range": 700,
        "intensity": 3,
        "color": "#ffe2ad"
      }
    ],
    "blockers": [{"at": "batente.borda", "radius": 24}]
  }
}
```

Cada luz segue dois pontos do mundo, a origem `at` e a direção `target`. `angle` é o semiângulo do feixe e aceita keyframes, assim como `intensity`. `offset` e `target_offset` são deslocamentos `[x, y, z]` nos eixos do mundo. A luz diminui com a distância e com o ângulo de incidência. Cada bloqueador é uma esfera invisível ancorada a um ponto e projeta uma sombra suave nos planos atrás dela.

Para uma sombra com contorno, use `{"at": "batente.borda", "points": [[-12, -80], [12, -80], [12, 70], [-12, 70]], "softness": 4}`. Os vértices ficam no plano XY local do ponto e acompanham sua posição, rotação e escala. `softness` controla a transição na borda em unidades locais.

A luz ambiente padrão da cena pode ser substituída por `ambient` nas superfícies. Use `"unlit": true` em uma superfície que deve manter suas próprias cores. Camadas `screen` ficam fora da iluminação.

Para prender um ponto a uma superfície inclinada, inclua uma restrição `{"type": "surface", "target": "piso", "source": "sola", "axis": "y", "clearance": -2}` na camada do sticker. A engine projeta a âncora `source` (ou o pivô) pelo eixo informado. Use `y` para pisos ou `z` para paredes voltadas para a câmera. `clearance` é uma distância assinada nesse eixo. A restrição aceita `weight` animado.

Na raiz da cena, `"contact_shadows": [{"at": "sticker.sola", "surface": "piso", "radius": 24, "height": 40}]` aplica uma sombra curta na própria superfície. Ela enfraquece até desaparecer à distância `height` e mantém os contornos e as transparências do plano. Configure `axis`, `aspect`, `opacity` e `color` se precisar.

No editor web, abra **Câmera e luz** abaixo da prévia. Escolha a luz para ajustar a abertura ou arraste na prévia para mover a origem ou a mira. Para a câmera, selecione o ponto de uma camada e clique na prévia para posicioná-lo no quadro. As alterações entram no histórico de desfazer e no rascunho da cena.

Abra **Vista lateral** para ver a câmera, o plano focal, as luzes e as camadas nos eixos de profundidade e altura. Selecione uma camada e arraste horizontalmente para editar o `z`. Em uma trilha animada, o arraste cria ou ajusta a chave no quadro atual. Os campos de inclinação editam a orientação X e Y da superfície.

### Keyframes

Cada propriedade numérica de transformação aceita um número fixo ou uma lista de objetos com `time`, `value` e `ease` opcional. Os tempos devem crescer estritamente dentro da duração da cena. `ease` controla a transição até o próximo keyframe. Use `linear`, `ease-in`, `ease-out`, `ease-in-out` ou `hold`. Antes da primeira chave e depois da última, o valor da chave mais próxima é mantido.

## API Python

```python
from engine25d import export_video, load_scene, render_frame

scene = load_scene("examples/horizonte.json")
render_frame(scene, 2.7).save("quadro.png")
export_video(scene, "horizonte.mp4")
```

A licença da fonte Noto Sans está em [OFL.txt](engine25d/fonts/OFL.txt).

## Personagens e timeline

A demonstração [personagens.json](examples/personagens.json) cria Luna e Nico por configuração e aplica o mesmo clipe de aceno aos dois. Depois, Nico toca três acordes com som, faíscas e tremor de câmera.

```bash
engine25d preview examples/personagens.json
engine25d render examples/personagens.json -o out/personagens.mp4
```

A prévia abre uma janela local com Python e Tkinter. Arraste a timeline ou clique nos marcadores, use as setas para avançar um quadro e espaço para reproduzir ou pausar. **Recarregar JSON** aplica as alterações do arquivo e conserva o quadro selecionado quando possível. Para ouvir a prévia, disponibilize FFmpeg e FFplay no PATH. A janela usa a mesma mixagem da exportação e aceita uma trilha adicional via `--audio`.

### Configurar um personagem

Acrescente uma camada `character`. O `id` identifica o personagem nos eventos e `x` e `y` posicionam seu ponto de apoio no chão. A pose de repouso já tem respiração, movimento de cabeça e piscadas. Use `idle_offset` em segundos para variar o ritmo entre personagens.

```json
{
  "type": "character",
  "id": "luna",
  "x": -182,
  "y": 174,
  "style": {
    "build": "slim",
    "height": 0.91,
    "face": "round",
    "hair": "bob",
    "outfit": "dress",
    "accessories": ["earrings"],
    "colors": {"clothes": "#ad5290", "lips": "#e03570"}
  }
}
```

| Campo em `style` | Opções |
| --- | --- |
| `build` | `slim`, `regular`, `broad` |
| `height` | De `0.75` a `1.3`. Define as proporções e o comprimento dos membros. |
| `face` | `oval`, `round`, `square` |
| `hair` | `short`, `bob`, `long`, `spiky`, `curly`, `ponytail`, `bun`, `bald` |
| `outfit` | `jacket`, `dress`, `tee`, `plate_armor`, `robe` (túnica longa até os tornozelos), `ranger` (gibão de couro com capa) |
| `accessories` | Lista com `earrings`, `aviators`, `guitar`, `wizard_hat`, `hood`, `beard`, `long_beard` e `elf_ears` |
| `body` | `masculine`, `feminine` ou `neutral`. Define sobrancelhas, cílios, lábios, blush e largura do pescoço. Sem o campo, `beard`/`long_beard` indicam `masculine` e `dress`, `earrings`, `long` ou `bob` indicam `feminine`. Declare sempre para não depender da dedução. |
| `colors` | Cores opcionais para `skin`, `hair`, `clothes`, `pants`, `accent`, `eyes`, `lips` e `cloak` (capa e capuz). Sem `lips`, só `feminine` usa batom; os outros corpos recebem lábios no tom da pele. |
| `ground_shadow` | `true` (padrão) desenha uma sombra de contato sob os pés. Use `false` quando a cena já desenha a sombra do personagem. |

`plate_armor` desenha couraça, ombreiras e braçadeiras nas articulações do personagem. Use `pose: "guard"` para dobrar os braços em repouso ou omita a pose para manter `idle`. As peças de `equipment` são desenhadas pela engine e acompanham a empunhadura.

```json
{
  "type": "character",
  "id": "paladina",
  "style": {
    "build": "broad",
    "outfit": "plate_armor",
    "colors": {"clothes": "#425e87", "accent": "#e7bc6e"}
  },
  "equipment": {"left_hand": "sun_shield", "right_hand": "sword"},
  "pose": "guard"
}
```

Os slots `left_hand` e `right_hand` aceitam `sword`, `sun_shield`, `staff`, `bow` ou `axe`. O cajado tem altura suficiente para tocar o chão a partir da mão em repouso. O arco curva para fora do corpo, e a corda fica a um palmo da empunhadura, do lado do arqueiro. A barba usa a cor `hair`, e o chapéu de mago usa `clothes`. O punho fecha no cabo da espada, com a guarda logo acima dos dedos e o pomo abaixo. A lâmina acompanha o antebraço quando o giro passa do alcance do pulso. O escudo fica preso ao antebraço, entre o cotovelo e o pulso, e a mão aparece na borda. Use equipamento de mão ou o acessório `guitar` na mesma personagem. Em âncoras, `hand` continua sendo um alias de `right_hand`.

### Regras de anatomia

Todo personagem nativo segue a anatomia humana vista de frente. Os testes em `tests/test_anatomy.py` verificam essas regras em todos os tipos de corpo, poses e ações. Uma ação nova precisa passar por eles.

- **Pernas.** Os tornozelos ficam sob o quadril. A postura nunca abre as pernas em "A". Quando o peso muda de lado, a perna inclina no máximo 5°.
- **Joelhos.** O joelho fica na linha entre o quadril e o tornozelo. Visto de frente, o joelho flexionado vai em direção à câmera, então a perna encurta em vez de arquear para o lado. O desvio permitido é de até 4°, para fora, sobre os dedos do pé.
- **Pés.** Cada pé vira levemente para o próprio lado. Os dois nunca apontam para o mesmo lado.
- **Caminhada.** O corpo de frente dá passos laterais. O pé de apoio fica fixo no chão, o pé no ar mantém a distância de uma passada e as pernas nunca se cruzam.
- **Pulso.** O objeto segurado só fica na vertical enquanto o pulso alcança essa posição, até 35°. Depois disso, ele gira junto com o antebraço.
- **Escudo.** O escudo fica preso ao antebraço e o centro dele fica entre o cotovelo e o pulso.

### Encadear ações e efeitos

Use `events` na raiz da cena. Cada evento recebe `time` em segundos ou `frame` com numeração a partir de zero. Agrupe os efeitos no mesmo evento quando quiser sincronizá-los.

```json
{
  "frame": 73,
  "label": "Acorde elétrico",
  "character": "nico",
  "anchor": "guitar",
  "action": "guitarra",
  "sound": {"src": "assets/acorde-demo.wav", "gain": 0.85},
  "spark": {"size": 1.35, "color": "#77ffe0", "duration": 0.42},
  "shake": {"strength": 7, "roll": 1.5, "duration": 0.24}
}
```

- `action` aceita `acenar`, `apontar`, `guitarra`, `falar` e `andar`. A ação de guitarra exige o acessório `guitar`. Use um nome simples ou um objeto com `name` e `duration` em segundos. Fala, gesto, palhetada e caminhada rodam em canais independentes. Duas ações que usam o mesmo canal precisam de intervalos distintos. A ação `falar` avulsa anima a boca em um ritmo regular.
- Para andar, anime a posição do personagem e use `"action": {"name": "andar", "duration": 3.2}` durante o deslocamento. O ciclo alterna apoio e balanço, mantém o pé de apoio preso no espaço e limita os passos à extensão da perna. Veja a cena [Caminhada](examples/caminhada.json).

- `levantar_escudo` exige `sun_shield` em uma das mãos. Com as duas equipadas, a ação usa `left_hand`. Ela ergue o escudo, transfere o peso e muda a expressão. Os pés mantêm suas posições relativas ao personagem enquanto ele estiver parado. Use uma duração maior para prolongar a pose antes da volta ao repouso.

```json
{"time": 0.35, "character": "paladina", "action": {"name": "levantar_escudo", "duration": 2.25}}
```

### Rigs de stickers por camadas

Um arquivo de rig reúne `layers` nomeadas, `slots` para conectar elementos externos e `clips` opcionais. Insira com `{"type": "rig", "id": "vigia", "src": "assets/vigia-rig.json", "bind": {"piso": "assoalho"}}`. As partes sem pai ficam sob a raiz do rig. No arquivo de rig, `$root` referencia a raiz e `$piso` referencia o slot. Na cena, use `vigia/cabeca.olhos` para um ponto de uma parte ou `{"play": {"clip": "vigia/reagir"}}` para tocar um clipe com seus vínculos padrão. Por padrão, cada papel do clipe se liga à parte de mesmo nome. O rig pode declarar `bind` no clipe para usar outros nomes ou a raiz.

Em uma restrição de duas articulações `reach`, use `"step": {"period": 0.82, "phase": 0.5, "lift": 16}` para alternar apoio e balanço. A fase é uma fração do ciclo. Durante o apoio, o alvo amostrado fica fixo no mundo. Durante o balanço, ele avança até o próximo apoio. O alvo pode usar `surface` para se ajustar ao piso. A cena [Rigs](examples/rigs.json) usa duas instâncias do [mesmo rig](examples/assets/vigia-rig.json) com reações e passos independentes.
- `spark` acompanha o personagem no ponto indicado por `anchor`. Use `hand` (padrão), `head`, `root` ou `guitar`. Para uma faísca em posição fixa, use `x`, `y` e `z` no evento e escolha `space` se quiser desenhá-la na tela.
- `sound` aceita um caminho relativo à cena ou um objeto com `src` e `gain`. Os sons são somados na exportação, incluindo uma faixa dada por `--audio`.
- `shake.strength` controla o deslocamento e `shake.roll` acrescenta oscilação angular em graus (0 a 45, padrão 0). Ambos decaem durante `shake.duration`. Camadas fixadas à tela ficam estáveis.

### Animar a partir do áudio

A cena [Riff automático](examples/ritmo-automatico.json) usa somente o arquivo de áudio para encontrar os ataques e posicionar palhetadas, faíscas e tremores.

```bash
engine25d preview examples/ritmo-automatico.json
engine25d render examples/ritmo-automatico.json -o out/ritmo-automatico.mp4
```

Acrescente `audio_analysis` na raiz da cena. Cada entrada recebe `src` relativo à cena, `character` e `mode`.

Pela prévia, use **Importar áudio** e escolha a análise e o personagem. A importação começa no quadro selecionado e salva a configuração na cena. Para soltar o arquivo diretamente na janela, instale a extensão opcional com `python -m pip install -e '.[drag-drop]'`.

```json
{
  "audio_analysis": [
    {"src": "riff.flac", "character": "nico", "mode": "beats", "sensitivity": 0.6},
    {"src": "narracao.wav", "character": "luna", "mode": "speech", "time": 0.5}
  ]
}
```

- `beats` encontra ataques fortes no áudio e liga cada um ao quadro mais próximo. A ação padrão é `guitarra`. Personalize `action`, `spark` e `shake` ou ajuste `sensitivity` de 0 a 1 e `min_interval` em segundos.
- `speech` controla a abertura da boca pelo volume de uma faixa de narração e marca fala e pausas na timeline. Grave ou forneça a voz em uma faixa separada para a música não interferir na animação labial.
- `time` desloca a entrada em segundos. O áudio é incluído no vídeo por padrão. Use `gain` para ajustar o volume ou `play: false` para usar a faixa apenas como fonte da análise.

### Editor visual e presets

Abra o editor para testar proporções, cores, cabelo, roupa e acessórios. O painel mostra a personagem na própria engine e permite experimentar as ações.

```bash
engine25d character --preset examples/assets/roqueiro-preset.json -o presets/meu-roqueiro.json
```

Reutilize o preset numa camada de cena com `style_file` e mantenha o posicionamento e o identificador na camada.

```json
{"type":"character", "id":"nico", "y":180, "style_file":"presets/meu-roqueiro.json"}
```

## Composição por camadas

A cena [composicao.json](examples/composicao.json) usa uma garra articulada para alcançar um objeto, uma luz que acompanha um personagem e uma câmera que mantém o grupo enquadrado. O riff dispara o mesmo clipe de pulso em dois objetos e emite faíscas no ponto de contato.

```bash
engine25d preview examples/composicao.json
engine25d render examples/composicao.json -o out/composicao.mp4
```

### Grupos, pontos e restrições

Qualquer camada com `id` pode ser referenciada pelo pivô (`objeto`) ou por um ponto nomeado (`objeto.ponta`). Os pontos em `anchors` aceitam `x`, `y`, `z` e `rotation` locais. Personagens também expõem `root`, `head`, `left_hand`, `right_hand`, `hand` e, se equipados, `guitar`. O identificador reservado `@camera` referencia a câmera. Use `type: "group"` para um nó invisível com transformação própria.

Em `camera.constraints`, use `{"type": "frame", "target": "personagem.head", "screen": [-120, 30], "focus": true}` para enquadrar um ponto e acompanhá-lo. `screen` usa pixels a partir do centro da cena, com `x` positivo à direita e `y` positivo para baixo. O padrão é `[0, 0]`. A posição é calculada com o zoom, a rotação e a profundidade da câmera. `focus: true` também leva `focus_z` à profundidade do ponto, para uso com `defocus`. Anime o `weight` de uma restrição posterior de 0 a 1 para migrar do alvo anterior para o novo na ordem da lista. A cena [Terror](examples/terror/scene.json) faz isso entre o rosto, um ponto que percorre o feixe da lanterna e o corpo.

Em cada restrição de quadro, `damping` define a inércia do acompanhamento em segundos e `dead_zone: [x, y]` define as margens em pixels ao redor de `screen`. Ambos são opcionais e valem zero por padrão. A suavização é calculada a partir do tempo da cena, então o quadro independe da ordem de reprodução ou de exportação.

```json
{"type":"group", "id":"objeto", "x":120, "anchors":{"ponta":{"x":20}}}
```

Em `parent`, informe a camada ou ponto ao qual o nó ficará preso. O filho herda deslocamento, profundidade, rotação, escala e opacidade. A escala atua em X e Y, e a profundidade é somada separadamente. Use o mesmo espaço (`world` ou `screen`) para as referências de hierarquia e restrição.

- `follow` alinha o pivô ao `target`. Use `source` para alinhar um ponto local em vez do pivô, `offset` para deslocar o alvo em seus próprios eixos e `depth: true` para copiar a profundidade. Na câmera, seguir um alvo em X/Y mantém esse ponto no centro.
- `aim` gira o eixo local +X em direção ao `target`. Use `source` para girar em torno de um ponto local e `offset.rotation` para corrigir a orientação do desenho. Na câmera 2.5D, essa operação inclina a imagem.
- `reach` articula duas partes. Coloque a restrição no primeiro nó, indique seu filho direto em `joint` e um ponto nomeado desse filho em `tip`. Use `bend: -1` ou `1` para escolher o lado da dobra. A ponta chega até o alcance possível mantendo o comprimento das partes. Deixe o filho sem outras restrições e declare `reach` por último no primeiro nó.
- As restrições aceitam um `weight` de 0 a 1, inclusive por keyframes. São resolvidas depois dos clipes e antes da projeção. Referências cíclicas são rejeitadas ao carregar a cena.

### Clipes por papéis e eventos

Declare o clipe em `clips`. Cada papel tem trilhas de `x`, `y`, `z`, `rotation`, `scale` ou `opacity`. A câmera usa `x`, `y`, `z`, `rotation` e `zoom`. Uma trilha usa um valor fixo ou keyframes locais ao clipe. Para somar ou multiplicar o valor existente, use `{"mode":"add","keys":[...]}` ou `{"mode":"multiply","keys":[...]}`. O modo padrão é `set`.

```json
{
  "clips": {
    "pulso": {
      "duration": 0.25,
      "tracks": {"sinal": {"scale": {"mode":"multiply", "keys":[
        {"time":0,"value":1}, {"time":0.09,"value":1.3}, {"time":0.25,"value":1}
      ]}}}
    }
  },
  "events": [
    {"time":1, "play":{"clip":"pulso","bind":{"sinal":"objeto"}}},
    {"time":2, "set":{"target":"objeto","opacity":0.6}},
    {"time":3, "at":"objeto.ponta", "spark":{"size":0.7}}
  ]
}
```

`play` aceita uma lista se quiser tocar vários clipes no mesmo evento. Ajuste a velocidade com `speed` e conserve o último valor com `hold: true`. `set` aplica valores persistentes. Alterações simultâneas são aplicadas na ordem declarada, com `set` antes de `play` dentro de cada evento. `at` prende as faíscas a qualquer nó ou ponto.

Em `audio_analysis`, use `on_beat` para disparar os efeitos de um evento em cada ataque. No modo de fala, use `on_speech` e `on_pause`. Esses objetos aceitam o conteúdo de um evento e recebem o tempo automaticamente. O campo `character` é opcional nesses gatilhos genéricos. Em uma entrada de fala com personagem, a animação da boca também continua ativa.

## Biblioteca de personagens e cenas

A biblioteca padrão fica na pasta `library/` do projeto. Para escolher outra, configure `ENGINE25D_LIBRARY` ou use `engine25d asset --library CAMINHO`.

- **Salvar preset** no editor registra o personagem na biblioteca. Os geradores de stickers registram a personagem animada e a cena separadamente.
- **Renderizar um MP4** registra a cena com as dependências. A janela de prévia também oferece **Salvar cena**. Personagens configurados na cena são registrados como presets.
- A biblioteca reaproveita uma revisão se o conteúdo for idêntico e guarda as anteriores quando ele muda. O pacote reúne a descrição, os assets de cena referenciados, as imagens, as fontes externas, os presets e o áudio. A trilha passada em `--audio` também é incluída.

```bash
engine25d asset save scene examples/composicao.json
engine25d asset save character examples/assets/roqueiro-preset.json
engine25d asset list
engine25d asset use CAMINHO_PARA_ASSET_JSON -o projetos/meu-clipe
```

`asset use` cria uma nova pasta com uma cópia editável e as dependências. Renderize a cópia de cena com `engine25d render projetos/meu-clipe/scene.json -o out/meu-clipe.mp4`. Para um preset, a cópia se chama `preset.json`.

### Usar um asset numa cena

Use `style_file` em camadas `character` para aproveitar presets. Para reaproveitar um personagem animado desenhado em camadas ou o visual de uma cena completa, crie uma camada `asset` que aponte para o JSON da biblioteca. Ela aceita as transformações, hierarquia e pontos de uma camada normal.

```json
{
  "type": "asset",
  "id": "sticker",
  "src": "../library/characters/mulher-sticker/REVISAO/asset.json",
  "start": 0.5,
  "rate": 1,
  "loop": true,
  "scale": 0.75
}
```

A camada aparece a partir de `start` e reproduz o visual com fundo transparente por padrão. Use `transparent: false` para incluir o fundo e `loop: true` para repetir. A cena principal controla a mixagem. Para reutilizar também toda a timeline e o áudio de uma cena, abra o asset como cena completa ou crie uma cópia com `asset use`.

## Editor visual da timeline

Abra uma cena de trabalho para editar e ouvir o resultado na mesma janela.

```bash
engine25d preview examples/composicao.json
```

- Clique na régua para avançar para um quadro. Clique em um item para selecioná-lo e abrir suas propriedades.
- Arraste um marcador ou a parte central de um clipe para mover o evento. Componentes disparados juntos conservam o mesmo início. Arraste a borda clara à direita para mudar a duração de um único componente.
- Use **Propriedades** para ajustar o início, a duração ou a intensidade. Conforme o item, o campo controla o volume, o tamanho das faíscas, a força do tremor ou a intensidade da animação. O redimensionamento de clipes compartilhados muda a velocidade daquela instância. Redimensionar um áudio recorta o trecho que será ouvido.
- **Novo marcador** e **Inserir clipe** acrescentam itens no quadro atual. A inserção vincula os papéis de um clipe que já existe no JSON. Use **+** e **−** para ampliar a régua e as barras de rolagem para navegar pelas faixas.
- Use **Desfazer** e **Refazer** ou `Ctrl+Z` e `Ctrl+Y`. **Salvar cena** (`Ctrl+S`) grava o JSON e registra uma revisão na biblioteca. Se o arquivo for uma revisão da biblioteca, abra uma cópia criada com `asset use` para editar e salvar.

Marcadores de análise de áudio podem ser corrigidos um a um. O ajuste fica na entrada de `audio_analysis`, sem alterar o clipe compartilhado, o arquivo de áudio ou o resultado dos outros ataques. Você pode ajustar o áudio da cena na faixa **Áudio** e ouvir a nova mixagem antes de salvar.

### Editor no navegador

A versão web usa a mesma engine, as mesmas cenas JSON e a mesma biblioteca do editor desktop. Inicie o servidor local na pasta do projeto:

```bash
engine25d web examples/composicao.json
```

Abra o endereço mostrado no terminal, normalmente `http://127.0.0.1:8765`. Use `--port 0` para escolher uma porta disponível ou `--audio CAMINHO` para incluir uma trilha adicional. A página é servida pelo processo Python local e a saída MP4 usa o FFmpeg da máquina.

- Arraste eventos e clipes, redimensione pela borda direita e ajuste os valores no painel de propriedades.
- Use **Reproduzir** para ouvir uma prévia em resolução reduzida. É possível ouvir o rascunho antes de salvar. **Exportar MP4** baixa a renderização na resolução original e guarda a revisão exportada na biblioteca.
- **Salvar cena** grava as alterações no JSON aberto. **Recarregar** lê de novo o arquivo do disco. **Importar áudio** aceita um arquivo do navegador e salva o áudio junto da cena ao manter a entrada.

### Trabalhar com várias cenas

No editor web, **Biblioteca** reúne as cenas de trabalho, as revisões salvas e os personagens. Abra um asset de cena como cópia editável ou insira um personagem na cena atual. **Nova cena** e **Duplicar cena atual** criam pastas de trabalho. O editor guarda alterações automaticamente como rascunho e recupera a última cena aberta ao reiniciar. **Salvar cena** grava o JSON e registra uma revisão. Se o JSON mudar fora do editor, a biblioteca oferece **Recuperar em uma cópia**.

O servidor guarda esses dados em `projects/` por padrão. Para usar outra pasta, passe `--projects CAMINHO` ou configure `ENGINE25D_PROJECTS`.

Na timeline:

- Use **Ctrl** ou **Shift** ao clicar para selecionar vários itens. Arraste qualquer item selecionado para mover o conjunto.
- **Encaixe** aproxima as bordas do próximo clipe ou marcador. Segure **Alt** ao arrastar para ignorar o encaixe.
- **Duplicar** copia o item selecionado para depois do original. **Apagar** remove o item ou, se a seleção for o marcador do evento, os componentes ligados a ele.
- Posicione o cursor dentro de um clipe e use **Dividir**. A ação está disponível para clipes reutilizáveis, ações de personagens e faixas de áudio comuns. A faixa usada pela análise permanece ligada aos gatilhos gerados a partir dela.

Em **Montagem**, adicione a cena atual ou revisões da biblioteca, ordene os planos e ajuste **Entrada** e **Saída** de cada um. O primeiro plano define a resolução e a taxa de quadros da saída. Uma trilha contínua pode tocar sobre todos os cortes junto com o áudio dos planos ou sozinha. **Exportar montagem** baixa um MP4 com a sequência completa.
