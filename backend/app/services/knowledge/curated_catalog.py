"""Curated institutional botanical & phytosanitary catalog (Embrapa, EPPO, Kew POWO, GBIF).

Contains strictly verified institutional summaries and official portal URLs for key cultivated
and ornamental species so the RAG layer grounds hypotheses in species-specific botany without
ever fabricating academic citations or recommending unverified fertilizer dosages.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.services.knowledge.schemas import KnowledgeTopic, ScientificReference


@dataclass(frozen=True)
class CuratedSpeciesEntry:
    scientific_name: str
    family: str
    common_names_pt: list[str]
    morphology_notes: list[str]
    common_diseases: list[str]
    common_pests: list[str]
    nutritional_profiles: dict[str, str]
    cultivation_notes: list[str]
    institutional_refs: list[tuple[str, KnowledgeTopic, str, str, str]] = field(
        default_factory=list
    )


# Keys are lowercase canonical scientific names
CURATED_SPECIES_CATALOG: dict[str, CuratedSpeciesEntry] = {
    "lactuca sativa": CuratedSpeciesEntry(
        scientific_name="Lactuca sativa",
        family="Asteraceae",
        common_names_pt=["Alface", "Alface-americana", "Alface crespa", "Alface lisa"],
        morphology_notes=[
            (
                "Folhas dispostas em roseta basal (formando cabeça compacta em variedades "
                "americanas/repolhudas na maturação)."
            ),
            (
                "Cotilédones ovais a espatulados e inteiros (diferente de Lepidium sativum, "
                "cujos cotilédones são profundamente trilobados)."
            ),
            (
                "Nervura central clara e pronunciada; margens lisas, onduladas ou crespas "
                "conforme a cultivar."
            ),
            "Plântulas jovens possuem folhas tenras sem lobos pinatipartidos profundos.",
        ],
        common_diseases=[
            (
                "Míldio da alface (Bremia lactucae): manchas cloróticas angulares limitadas "
                "pelas nervuras com esporulação esbranquiçada na face inferior."
            ),
            (
                "Septoriose (Septoria lactucae): manchas pardas irregulares em folhas mais "
                "velhas com pontuações escuras (picnídios)."
            ),
            (
                "Mofo-branco (Sclerotinia sclerotiorum): podridão mole na base/colo com "
                "micélio branco algodonoso."
            ),
            (
                "Vira-cabeça (TSWV / Orthotospovirus): bronzeamento, deformação foliar e "
                "paralisação do crescimento apical."
            ),
        ],
        common_pests=[
            (
                "Pulgões (Nasonovia ribisnigri, Myzus persicae): colônias no verso das "
                "folhas novas, encarquilhamento e melada."
            ),
            "Tripes (Frankliniella occidentalis): raspagem prateada nas folhas e vetor de viroses.",
            "Mosca-branca (Bemisia tabaci) e lagartas desfolhadoras.",
        ],
        nutritional_profiles={
            "Cálcio (Ca)": (
                "Deficiência associada à queima de bordas ('tipburn') em folhas novas/internas; "
                "frequentemente induzida por transpiração irregular ou flutuação hídrica, "
                "exigindo confirmação técnica."
            ),
            "Nitrogênio (N)": (
                "Clorose generalizada iniciando nas folhas mais velhas (nutriente móvel) "
                "acompanhada de redução do porte."
            ),
            "Potássio (K)": (
                "Amarelecimento seguido de necrose marginal nas folhas basais/mais velhas."
            ),
            "Magnésio (Mg)": (
                "Clorose internerval em folhas mais velhas mantendo as nervuras esverdeadas."
            ),
            "Boro (B)": (
                "Encarquilhamento, espessamento e necrose nos pontos de crescimento jovens."
            ),
            "Ferro (Fe)": (
                "Clorose internerval em folhas novas mantendo nervuras finas verdes "
                "(comum em pH elevado)."
            ),
        },
        cultivation_notes=[
            (
                "Prefere temperaturas amenas (15–22 °C), boa luminosidade e substrato bem "
                "drenado sem encharcamento."
            ),
            (
                "Evitar molhamento prolongado das folhas no fim da tarde para reduzir risco "
                "de doenças fúngicas."
            ),
        ],
        institutional_refs=[
            (
                "Embrapa Hortaliças",
                "cultivation",
                "Cultura da Alface (Lactuca sativa) — Manejo, Doenças e Distúrbios Fisiológicos",
                "https://www.embrapa.br/hortalicas/alface",
                (
                    "Referência institucional da Embrapa Hortaliças sobre cultivo, doenças "
                    "e distúrbios nutricionais da alface."
                ),
            ),
            (
                "EPPO Global Database",
                "diseases",
                "Lactuca sativa (LACSA) — Taxonomia e Patógenos Associados",
                "https://gd.eppo.int/taxon/LACSA",
                (
                    "Registro oficial EPPO de taxonomia e pragas/patógenos associados "
                    "a Lactuca sativa."
                ),
            ),
            (
                "Kew — Plants of the World Online (POWO)",
                "taxonomy",
                "Lactuca sativa L. — Perfil Taxonômico e Distribuição",
                "https://powo.science.kew.org/taxon/urn:lsid:ipni.org:names:228457-1",
                "Autoridade taxonômica Kew POWO para Lactuca sativa (Asteraceae).",
            ),
        ],
    ),
    "lepidium sativum": CuratedSpeciesEntry(
        scientific_name="Lepidium sativum",
        family="Brassicaceae",
        common_names_pt=["Mastruço", "Agrião-de-jardim", "Mastruz-miúdo"],
        morphology_notes=[
            (
                "Cotilédones caracteristicamente tripartidos/trilobados (traço morfológico "
                "distintivo frente à alface)."
            ),
            "Folhas basais profundamente pinatipartidas ou recortadas em segmentos estreitos.",
            "Caule fino ereto e aroma/sabor picante típico da família Brassicaceae.",
        ],
        common_diseases=[
            "Tombamento de plântulas (Pythium spp., Rhizoctonia solani) em substratos encharcados.",
            "Ferrugem-branca das crucíferas (Albugo candida) com pústulas esbranquiçadas.",
            "Míldio das brássicas (Hyaloperonospora parasitica).",
        ],
        common_pests=[
            "Pulgões das crucíferas (Brevicoryne brassicae).",
            "Pulga-das-crucíferas (Phyllotreta spp.) causando pequenas perfurações circulares.",
        ],
        nutritional_profiles={
            "Nitrogênio (N)": "Amarelecimento uniforme de folhas mais velhas e vigor reduzido.",
            "Enxofre (S)": (
                "Clorose em folhas jovens (brássicas apresentam demanda relevante por enxofre)."
            ),
            "Magnésio (Mg)": "Clorose internerval em folhas basais.",
        },
        cultivation_notes=[
            "Ciclo curto, aprecia substrato leve, drenado e luminosidade moderada a plena.",
        ],
        institutional_refs=[
            (
                "EPPO Global Database",
                "taxonomy",
                "Lepidium sativum (LEPSA) — Perfil Taxonômico e Pragas Associadas",
                "https://gd.eppo.int/taxon/LEPSA",
                "Registro oficial EPPO para Lepidium sativum (Brassicaceae).",
            ),
            (
                "Kew — Plants of the World Online (POWO)",
                "taxonomy",
                "Lepidium sativum L. — Perfil Taxonômico",
                "https://powo.science.kew.org/taxon/urn:lsid:ipni.org:names:286366-1",
                "Autoridade taxonômica Kew POWO para Lepidium sativum.",
            ),
        ],
    ),
    "eruca vesicaria": CuratedSpeciesEntry(
        scientific_name="Eruca vesicaria",
        family="Brassicaceae",
        common_names_pt=["Rúcula"],
        morphology_notes=[
            "Folhas lirado-pinatífidas com lobo terminal maior e nervura central esbranquiçada.",
            "Cotilédones chanfrados/cordiformes típicos de Brassicaceae.",
        ],
        common_diseases=[
            (
                "Mancha-de-alternária (Alternaria brassicicola): manchas circulares escuras "
                "concêntricas."
            ),
            "Míldio (Hyaloperonospora parasitica).",
        ],
        common_pests=[
            "Pulgões, pulga-das-crucíferas e vaquinha (Diabrotica speciosa).",
        ],
        nutritional_profiles={
            "Nitrogênio (N)": "Clorose difusa iniciando nas folhas mais velhas.",
            "Potássio (K)": "Queima marginal em folhas maduras.",
        },
        cultivation_notes=[
            (
                "Necessita de boa drenagem e luz solar direta moderada; calor extremo acelera "
                "o pendoamento."
            ),
        ],
        institutional_refs=[
            (
                "EPPO Global Database",
                "taxonomy",
                "Eruca vesicaria (ERUVE) — Perfil Taxonômico",
                "https://gd.eppo.int/taxon/ERUVE",
                "Registro oficial EPPO para Eruca vesicaria.",
            ),
        ],
    ),
    "solanum lycopersicum": CuratedSpeciesEntry(
        scientific_name="Solanum lycopersicum",
        family="Solanaceae",
        common_names_pt=["Tomate", "Tomateiro"],
        morphology_notes=[
            (
                "Folhas compostas imparipinadas com folíolos serrilhados e tricomas "
                "glandulares aromáticos."
            ),
        ],
        common_diseases=[
            "Requeima (Phytophthora infestans): manchas encharcadas escuras de avanço rápido.",
            (
                "Pinta-preta (Alternaria solani): lesões concêntricas com halo amarelado "
                "em folhas velhas."
            ),
            "Septoriose (Septoria lycopersici): pequenas manchas circulares com centro claro.",
        ],
        common_pests=[
            "Traça-do-tomateiro (Tuta absoluta), mosca-branca (Bemisia tabaci) e ácaro-rajado.",
        ],
        nutritional_profiles={
            "Cálcio (Ca)": "Associado à podridão apical em frutos e necrose em brotações novas.",
            "Magnésio (Mg)": "Clorose internerval pronunciada nas folhas inferiores.",
            "Nitrogênio (N)": "Amarelecimento uniforme em folhas basais e caules delgados.",
            "Potássio (K)": "Necrose marginal nas folhas mais velhas.",
        },
        cultivation_notes=[
            (
                "Exige alta luminosidade, tutoramento, ventilação entre folhas e irrigação "
                "regular na base."
            ),
        ],
        institutional_refs=[
            (
                "Embrapa Hortaliças",
                "cultivation",
                "Cultura do Tomate (Solanum lycopersicum) — Pragas, Doenças e Manejo",
                "https://www.embrapa.br/hortalicas/tomate",
                "Documentação técnica institucional da Embrapa Hortaliças para tomateiro.",
            ),
            (
                "EPPO Global Database",
                "diseases",
                "Solanum lycopersicum (LYPES) — Patógenos e Pragas",
                "https://gd.eppo.int/taxon/LYPES",
                "Base global EPPO para Solanum lycopersicum.",
            ),
        ],
    ),
    "monstera deliciosa": CuratedSpeciesEntry(
        scientific_name="Monstera deliciosa",
        family="Araceae",
        common_names_pt=["Costela-de-adão"],
        morphology_notes=[
            (
                "Folhas grandes, coriáceas, cordiformes; inteiras na fase juvenil e "
                "fenestradas/lobadas na maturação."
            ),
            "Raízes aéreas adventícias nos nós do caule trepador.",
        ],
        common_diseases=[
            "Podridão radicular (Pythium / Phytophthora) associada a substrato encharcado.",
            "Manchas foliares bacterianas ou fúngicas em ambientes pouco ventilados.",
        ],
        common_pests=[
            "Cochonilhas, tripes e ácaros-aranha na face abaxial das folhas.",
        ],
        nutritional_profiles={
            "Nitrogênio (N)": "Amarelecimento progressivo das folhas mais antigas.",
            "Ferro (Fe)": "Clorose internerval em folhas recém-emitidas.",
            "Magnésio (Mg)": "Clorose internerval em folhas maduras.",
        },
        cultivation_notes=[
            "Luz indireta brilhante, substrato aerado com casca/fibra e drenagem eficiente.",
        ],
        institutional_refs=[
            (
                "Kew — Plants of the World Online (POWO)",
                "taxonomy",
                "Monstera deliciosa Liebm. — Perfil Taxonômico e Habitat",
                "https://powo.science.kew.org/taxon/urn:lsid:ipni.org:names:162544-2",
                "Autoridade taxonômica Kew POWO para Monstera deliciosa.",
            ),
        ],
    ),
    "ocimum basilicum": CuratedSpeciesEntry(
        scientific_name="Ocimum basilicum",
        family="Lamiaceae",
        common_names_pt=["Manjericão"],
        morphology_notes=[
            (
                "Folhas opostas cruzadas, ovais, lisas ou levemente côncavas, caule "
                "quadrangular aromático."
            ),
        ],
        common_diseases=[
            (
                "Míldio do manjericão (Peronospora belbahrii): clorose limitada pelas nervuras "
                "e esporulação acinzentada na face inferior."
            ),
            "Murcha-de-fusário (Fusarium oxysporum f. sp. basilicum).",
        ],
        common_pests=[
            "Pulgões, mosca-branca e vaquinhas.",
        ],
        nutritional_profiles={
            "Nitrogênio (N)": "Folhas basais amareladas e crescimento lento.",
            "Magnésio (Mg)": "Clorose entre nervuras nas folhas inferiores.",
        },
        cultivation_notes=[
            "Sol direto moderado (4–6 h/dia), substrato drenado e poda de inflorescências.",
        ],
        institutional_refs=[
            (
                "EPPO Global Database",
                "diseases",
                "Ocimum basilicum (OCIBA) — Taxonomia e Patógenos",
                "https://gd.eppo.int/taxon/OCIBA",
                "Base EPPO para Ocimum basilicum.",
            ),
        ],
    ),
    "capsicum annuum": CuratedSpeciesEntry(
        scientific_name="Capsicum annuum",
        family="Solanaceae",
        common_names_pt=["Pimentão", "Pimenta"],
        morphology_notes=[
            "Folhas simples, lanceoladas a ovadas, margens inteiras e superfície lisa brilhante.",
        ],
        common_diseases=[
            "Mancha-bacteriana (Xanthomonas spp.), antracnose (Colletotrichum spp.) e oídio.",
        ],
        common_pests=[
            "Ácaro-branco (Polyphagotarsonemus latus), pulgões e tripes.",
        ],
        nutritional_profiles={
            "Cálcio (Ca)": "Podridão apical nos frutos e distorção de brotações jovens.",
            "Magnésio (Mg)": "Clorose internerval em folhas mais velhas.",
        },
        cultivation_notes=[
            (
                "Boa insolação, drenagem eficiente e acompanhamento regular da face "
                "inferior das folhas."
            ),
        ],
        institutional_refs=[
            (
                "Embrapa Hortaliças",
                "cultivation",
                "Cultura do Pimentão (Capsicum annuum) — Manejo e Fitossanidade",
                "https://www.embrapa.br/hortalicas/pimentao",
                "Guia institucional Embrapa Hortaliças para Capsicum annuum.",
            ),
        ],
    ),
}


def lookup_curated_species(scientific_name: str | None) -> CuratedSpeciesEntry | None:
    """Return curated institutional botanical entry for a canonical scientific name."""
    if not scientific_name:
        return None
    key = " ".join(scientific_name.strip().lower().split())
    if key in CURATED_SPECIES_CATALOG:
        return CURATED_SPECIES_CATALOG[key]
    # Match binomial genus + epithet when author/variety suffix is present
    parts = key.split()
    if len(parts) >= 2:
        binomial = f"{parts[0]} {parts[1]}"
        return CURATED_SPECIES_CATALOG.get(binomial)
    return None


def build_curated_references(entry: CuratedSpeciesEntry) -> list[ScientificReference]:
    """Materialize ScientificReference items with current UTC retrieval timestamp."""
    now_iso = datetime.now(UTC).strftime("%Y-%m-%d")
    refs: list[ScientificReference] = []
    for idx, (source_name, topic, title, url, summary) in enumerate(entry.institutional_refs, 1):
        refs.append(
            ScientificReference(
                ref_id=f"CUR-{idx}",
                source_name=source_name,
                source_tier="institutional_curated",
                topic=topic,
                title=title,
                url=url,
                retrieved_at=now_iso,
                summary=summary,
            )
        )
    return refs
