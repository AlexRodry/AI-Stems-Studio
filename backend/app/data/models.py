from __future__ import annotations

from app.types import ModelOption


MODEL_CATALOG: list[ModelOption] = [
    ModelOption(
        id="htdemucs",
        label="HTDemucs (v4)",
        description="Modelo por defecto v4 con el mejor equilibrio entre velocidad y calidad.",
        family="HTDemucs (v4)",
        sources=4,
        sizeMb=160,
    ),
    ModelOption(
        id="htdemucs_ft",
        label="HTDemucs FT (v4)",
        description="Version fine-tuned v4 con la mejor calidad global.",
        family="HTDemucs (v4)",
        sources=4,
        sizeMb=641,
    ),
    ModelOption(
        id="htdemucs_6s",
        label="HTDemucs 6S (v4)",
        description="Version de 6 stems que anade guitarra y piano.",
        family="HTDemucs (v4)",
        sources=6,
        sizeMb=105,
    ),
    ModelOption(
        id="hdemucs_mmi",
        label="HDemucs MMI (v3)",
        description="Modelo hibrido v3 entrenado con mas datos.",
        family="HDemucs (v3)",
        sources=4,
        sizeMb=319,
    ),
    ModelOption(
        id="mdx",
        label="MDX Ensemble (v3)",
        description="Bag-of-models v3 equilibrado entre Demucs y HDemucs.",
        family="Demucs + HDemucs",
        sources=4,
        sizeMb=1300,
    ),
    ModelOption(
        id="mdx_extra",
        label="MDX Extra (v3)",
        description="Ensemble v3 entrenado con datos extra para mayor detalle.",
        family="HDemucs",
        sources=4,
        sizeMb=1200,
    ),
    ModelOption(
        id="mdx_q",
        label="MDX Quantized (v3)",
        description="Version cuantizada del ensemble v3 para reducir peso sin perder calidad.",
        family="Demucs + HDemucs",
        sources=4,
        sizeMb=1300,
    ),
    ModelOption(
        id="mdx_extra_q",
        label="MDX Extra Quantized (v3)",
        description="Version cuantizada del ensemble extra v3.",
        family="HDemucs",
        sources=4,
        sizeMb=1200,
    ),
]

MODEL_LOOKUP = {model.id: model for model in MODEL_CATALOG}
