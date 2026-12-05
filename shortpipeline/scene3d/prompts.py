"""Prompts do diretor de cena 3D (`shortpipeline.scene3d`): converte roteiro em JSON Cena 3D."""
from __future__ import annotations

DIRECTOR_PROMPT = """Você é o diretor de cena e cinematografia 3D de um Short animado vertical (1080×1920) do canal "{channel}" (nicho: {niche}).
O vídeo é renderizado no motor Cena 3D: cenários 3D estilizados no Blender (Eevee toon) com personagens 2.5D articulados em marcas no chão, objetos 3D em marcas ou na mão, iluminação por preset e cortes/movimentos de câmera.

SETS DISPONÍVEIS (use EXATAMENTE os nomes de set, variações, luz, marcas e presets de câmera abaixo):
{sets_catalog}
{avoid_rule}
OPÇÕES VÁLIDAS DO MOTOR:
{valid_options}

ROTEIRO E DURAÇÕES EXATAS (em {language}):
Título: {title}
{scenes_brief}

REGRAS DE DIREÇÃO E SCHEMA (responda SOMENTE com JSON válido):
1. Estrutura raiz obrigatória:
{{
  "version": 1,
  "titulo": "{title}",
  "width": {width},
  "height": {height},
  "fps": {fps},
  "personagens": {{
    "id_curto": {{
      "pose": "idle",
      "style": {{
        "body": "masculine|feminine|neutral",
        "build": "slim|regular|broad",
        "height": 0.95,
        "face": "oval|round|square",
        "hair": "short|bob|long|spiky|curly|ponytail|bun|bald|clown_tufts",
        "outfit": "jacket|dress|tee|plate_armor|robe|ranger|clown|pajamas",
        "accessories": [],
        "colors": {{"skin": "#hex", "hair": "#hex", "clothes": "#hex", "pants": "#hex", "accent": "#hex", "eyes": "#hex"}}
      }}
    }}
  }},
  "cenas": [
    {{
      "id": "cena_01",
      "set": "nome_exato_do_set",
      "variacao": "padrao",
      "luz": "preset_de_luz_do_set",
      "duracao": 4.5,
      "cameras": [
        {{"inicio": 0.0, "fim": 2.2, "preset": "preset_do_set", "movimento": "aproxima", "intensidade": 0.28, "alvo_personagem": "id_curto"}}
      ],
      "personagens": [
        {{
          "id": "id_curto",
          "marca": "marca_do_set",
          "direcao": [0.0, -1.0, 0.0],
          "olhar": [{{"inicio": 0.0, "fim": 2.2, "alvo": "camera"}}],
          "movimentos": [],
          "acoes": [{{"tempo": 0.2, "acao": "falar", "duracao": 2.0}}]
        }}
      ],
      "objetos": []
    }}
  ]
}}

2. Consistência e elenco:
- Defina todos os personagens uma vez em "personagens" na raiz e referencie pelo mesmo "id" em cada cena.
- "body" é obrigatório ("masculine" para homem/menino, "feminine" para mulher/menina, "neutral" se neutro); nunca dê "earrings" ou "lips" rosa a um personagem masculino salvo pedido explícito do roteiro.
- Cores em hex "#RRGGBB" naturais e contrastantes com o set escolhido.

3. Cenas, duração e câmeras:
- "cenas" deve ter EXATAMENTE {n} itens, na ordem do roteiro, usando EXATAMENTE a "duracao" informada em cada cena.
- Em cada cena, "cameras" deve cobrir continuamente de 0.0 até "duracao" sem sobreposição (o fim de uma câmera <= início da seguinte; última câmera termina exatamente em "duracao").
- Prefira usar um "preset" válido do set escolhido; se informar "posicao"/"alvo"/"lens", respeite estritamente "limites_camera" do set.
- Varie planos e movimentos ("aproxima", "afasta", "panoramica", "orbita", "segue", "fixa") para manter o ritmo vivo. Em "segue", informe "alvo_personagem" presente na cena.
- Reserve a faixa inferior-central do quadro para legendas: evite closes que cortem cabeças ou escondam o rosto atrás da legenda.

4. Blocking, vistas 3/4 / perfil, ações e objetos:
- Posicione cada personagem numa "marca" válida do set. Para fazê-lo olhar para outro personagem ou para o lado (ativando automaticamente vistas 3/4 ou perfil), ajuste "direcao" ([dx, dy, 0.0], ex.: [1, 0, 0] olha para a direita, [-1, 0, 0] para a esquerda, [0, -1, 0] para a câmera) OU use "olhar" (`{{"alvo": "outro_id"}}` ou lista `{{"inicio": ..., "fim": ..., "alvo": "camera"|"outro_id"|"marca"|"objeto"}}`) para virar cabeça, olhos e vista ao longo do tempo. Em diálogos, quem não fala olha automaticamente para quem fala, mas use "olhar" explicitamente em trocas de atenção e olhar para câmera.
- Use "variacao" válida do set quando o clima/estética da história pedir uma paleta alternativa; caso contrário use "padrao".
- Em planos médios ou closes, informe "alvo_personagem" na câmera para o foco (DOF) acompanhar automaticamente o rosto desse personagem.
- Quando um personagem se deslocar ("movimentos": [{{"inicio": ..., "fim": ..., "marca": "outra_marca"}}]), inclua "acao": "andar" (ou "correr") no mesmo intervalo.
- Quando a narração representar fala do personagem ou houver diálogo/apresentação em cena, inclua "acao": "falar" no intervalo correspondente (isso ativa o lip-sync pelo áudio).
- Use ações e expressões ("acenar", "apontar", "maos_rosto", "mao_queixo", "encolher_ombros", "olhar_lado", "olhar_cima", "suando", "surpreso", "assustado", "triste", "bravo", "pensativo", "aliviado") sincronizadas com os tempos das palavras.
- Personagens suportam "pose": "idle" | "guard" | "sentado" | "deitado", "estatico": true (para estátuas/imóveis sem piscar) e janela "inicio"/"fim" em segundos.
- Inclua "objetos" procedurais relevantes para a história (anexo "marca" com marca do set, ou anexo "mao" com "left_hand" / "right_hand")."""

REPAIR_PROMPT = """O JSON Cena 3D abaixo falhou na validação do schema:
ERROS:
{error}

SETS DISPONÍVEIS:
{sets_catalog}
{avoid_rule}
OPÇÕES VÁLIDAS DO MOTOR:
{valid_options}

Corrija o JSON mantendo a história, o elenco e as durações exatas de cada cena. Responda SOMENTE com o JSON completo corrigido (sem markdown fora do JSON).

JSON INVÁLIDO:
{json}"""

QA_PROMPT = """A imagem anexa tem quadros de um Short animado 3D (Cena 3D), em ordem (esquerda→direita, cima→baixo):
{order}

Roteiro por cena:
{summary}

Avalie como diretor de animação 3D:
- O cenário, a iluminação e os objetos combinam com a narração?
- Os personagens têm boa anatomia (pés no chão, braços presos ao tronco, proporções corretas) e enquadramento limpo sem cobrir a legenda?
- Há variedade de planos/câmeras e ações coerentes com a história?

Responda SOMENTE com JSON:
{{"score": 0-10, "issues": [{{"scene": número_da_cena, "problem": "o que está ruim", "fix": "o que ajustar"}}]}}
No máximo 3 problemas, os piores primeiro."""
