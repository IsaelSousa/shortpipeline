# Motor Cena 3D (`shortpipeline/scene3d`)

Motor reutilizável que combina cenários 3D estilizados no Blender 5.3 (Eevee, shader toon de 3 tons + contorno `#271f33`) com personagens 2.5D do `engine25d` como planos-billboard travados no eixo Z, com sombra de contato sob os pés, resposta sutil à luz da cena, objetos em marcas ou acompanhando a mão via anchors, cache por cena e renderização paralela.

## CLI

```bash
# Validar roteiro JSON
uv run python -m shortpipeline.scene3d validate data/scene3d-fase1/historia_exemplo.json

# Renderizar preview (540x960 @ 15fps)
uv run python -m shortpipeline.scene3d render cena.json -o out_preview.mp4 --preview

# Renderizar final (1080x1920 @ 30fps)
uv run python -m shortpipeline.scene3d render cena.json -o out.mp4

# Gerar preview.jpg dos sets em assets/sets/
uv run python -m shortpipeline.scene3d preview-set
```

Opções úteis de `render`:
- `--no-cache`: ignora o cache por cena em `data/scene3d_cache/`.
- `--workers N`: limita o paralelismo entre cenas.
- `--cache-dir PATH`: define diretório de cache customizado.

---

## Formato de Set (`assets/sets/<nome>/`)

Cada set fica em um subdiretório próprio com:
- `build_set.py` (construtor procedural Python preferido) **ou** arquivo `.blend` CC0;
- `manifest.json` descrevendo tags, paleta, marcas no chão, câmeras, limites e presets de luz;
- `preview.jpg` gerado pela câmera `aberto` no preset `luz_padrao`.

### Estrutura do `manifest.json`

| Campo | Descrição |
| --- | --- |
| `name`, `tags`, `license` | Nome, tags semânticas e licença (`CC0 / procedural`). |
| `script` ou `blend` | Caminho relativo para `build_set.py` ou `.blend`. |
| `paleta` | Cores hex `[sombra, meio, brilho]` dos materiais toon + `ink` (`#271f33`). |
| `marcas` | Dicionário `{nome: {posicao: [x, y, z], direcao: [dx, dy, dz]}}` no chão (`z = 0`). |
| `cameras` | Câmeras prontas (`aberto`, `dois`, `close_<marca>`, `de_cima`), cada uma com `posicao`, `alvo`, `lens`. |
| `limites_camera` | Intervalos válidos `{x: [min, max], y: [...], z: [...], lens: [...]}`. |
| `luz_padrao` / `presets_luz` | Presets (`dia`, `entardecer`, `noite`) com mundo, sol, luzes extras, emissivos e `character_lighting`. |

Sets incluídos na Fase 1:
- `assets/sets/sala/` (interior com janela, sofá, tapete, mesa de centro, planta e luminária)
- `assets/sets/rua_noite/` (exterior urbano com calçada, asfalto, faixa, fachadas, poste de luz, banco e hidrante)

---

## Formato do JSON da Cena (`cena.json`)

Aceita uma cena única na raiz (`"set": ...`) ou múltiplas cenas (`"cenas": [...]`) com elenco compartilhado em `"personagens"`.

```json
{
  "version": 1,
  "titulo": "Exemplo",
  "width": 1080,
  "height": 1920,
  "fps": 30,
  "personagens": {
    "lucas": { "style": { "body": "masculine", "outfit": "jacket" } }
  },
  "cenas": [
    {
      "id": "cena_01",
      "set": "sala",
      "luz": "dia",
      "duracao": 6.0,
      "cameras": [
        { "inicio": 0.0, "fim": 3.0, "preset": "dois", "movimento": "aproxima" },
        { "inicio": 3.0, "fim": 6.0, "preset": "close_centro", "movimento": "orbita", "angulo_graus": 14 }
      ],
      "personagens": [
        {
          "id": "lucas",
          "marca": "centro",
          "movimentos": [{ "inicio": 0.5, "fim": 2.5, "marca": "sofa" }],
          "acoes": [{ "tempo": 0.4, "acao": "acenar", "duracao": 1.5 }]
        }
      ],
      "objetos": [
        {
          "id": "caneca",
          "tipo": "procedural",
          "modelo": "caneca",
          "cor": "#D65D45",
          "anexo": { "tipo": "mao", "personagem": "lucas", "mao": "right_hand" }
        }
      ]
    }
  ]
}
```

### Movimentos de câmera suportados
- `fixa`: câmera parada no enquadramento.
- `aproxima`: push-in suave em direção ao alvo.
- `afasta`: pull-out suave afastando do alvo.
- `panoramica`: varredura horizontal do alvo (`deslocamento` ou `alvo_final`).
- `orbita` / `orbita_limitada`: arco azimutal limitado ao redor do alvo (`angulo_graus` em `[-45, 45]`), respeitando `limites_camera`.
- `segue`: acompanha a posição 3D de `alvo_personagem` no chão.

### Objetos de cena (`objetos`)
- `tipo: "procedural"` (`caneca`, `lanterna`, `livro`, `caixa`, `celular`, `garrafa`, `vaso`) ou `tipo: "gltf"` (`arquivo: "...glb"`).
- `anexo.tipo: "marca"` (posiciona sobre uma marca do set + `offset`) ou `anexo.tipo: "mao"` (acompanha `left_hand` / `right_hand` / `hand` pelos anchors exportados por quadro do `engine25d`).

---

## Fase 2 — Vistas 3/4 e Perfil, Diretor IA e Integração no Pipeline

### 1. Vistas de personagem (`front` / `three_quarter` / `profile`) e lip-sync
- O `engine25d` (`engine25d/character.py` e `character_art.py`) suporta `style.view` (`front`, `three_quarter`, `profile`), com anatomia dedicada para 3/4 e perfil (joelho dobrando para a frente no passo, braços em camadas frente/trás, cabeça/nariz/olho único e sapatos voltados para a direção da marcha).
- Durante a exportação (`shortpipeline/scene3d/character_export.py`), o motor calcula quadro a quadro o ângulo horizontal entre a direção do personagem (`direcao` da marca, override explícito ou vetor de movimento em `movimentos`) e a posição da câmera ativa (`shortpipeline/scene3d/camera.py`):
  - `<= 25°`: `front`;
  - `25° – 65°`: `three_quarter` (com espelhamento automático esquerda/direita e espelhamento dos anchors);
  - `> 65°`: `profile` (com espelhamento automático esquerda/direita e espelhamento dos anchors).
- O campo opcional `view` (`"auto"` padrão, `"front"`, `"three_quarter"`, `"profile"`) pode fixar a vista de um personagem quando desejado.
- Quando a cena possui arquivo de narração (`audio` na cena ou `audio/NN.mp3` do pipeline) e o personagem executa a ação `"falar"`, a abertura da boca é dirigida pelo envelope real da fala via `engine25d.audio_analysis`.

### 2. Diretor IA (`shortpipeline/scene3d/prompts.py` e `director.py`)
- `DIRECTOR_PROMPT` recebe o roteiro, as durações exatas, os tempos de palavras e o catálogo gerado dinamicamente a partir dos `manifest.json` de `assets/sets/`, produzindo um JSON `scene3d` completo (escolha de set, preset de luz, elenco com `body`/`hair`/`outfit`, blocking em marcas, ações/expressões, objetos e planos de câmera).
- `direct_scene3d(...)` normaliza durações exatas da narração, valida com `load_project_data(...)` e executa **1 tentativa de reparo** com `REPAIR_PROMPT` caso ocorram erros de schema.

### 3. Integração no pipeline (`animated.engine = "cena3d"`)
- Em **Canais → Short animado → Motor de animação** (`web/js/channels.js` e `config.ANIMATED_ENGINES`), é possível escolher `cena3d` ao lado de `motion` e `engine25d`.
- O módulo `shortpipeline/pipeline/animated_scene3d.py` conecta um job `kind="animado"` às etapas normais:
  1. `pesquisa` / `roteiro` / `narracao` (provedor de narração configurado no canal, ex.: `ai33`);
  2. `storyboard`: dirige o `scene3d/project.json` com as durações reais da narração;
  3. `som`: gera a mixagem de efeitos e ambientes;
  4. `preview` (`540x960 @ 15fps`) + `qualidade` (revisão visual opcional via Codex);
  5. `render`: renderiza no Blender (`1080x1920 @ 30fps`) com lip-sync de áudio e cache, gera capa, queima legendas ASS e monta `final.mp4` com narração, SFX e música.
