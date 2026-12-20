import type { BlogArticle } from "./types";

/**
 * Editorial botanical articles for the FolhaLab Blog.
 * To publish a new article, add an entry here with `published: true`:
 * routes, metadata, JSON-LD, category listings, search, and sitemap.xml update automatically.
 *
 * All scientific references point exclusively to real, verifiable botanical institutions.
 */
export const BLOG_ARTICLES: BlogArticle[] = [
  {
    slug: "como-identificar-uma-planta-pela-fotografia",
    title: "Como identificar uma planta pela fotografia com rigor botânico",
    seoTitle: "Como identificar uma planta pela fotografia com rigor botânico",
    metaDescription:
      "Aprenda o que influencia a precisão da identificação vegetal por foto, como evitar confusões entre espécies semelhantes e qual o papel das bases taxonômicas.",
    excerpt:
      "Entenda por que iluminação, foco em caracteres diagnósticos e comparação entre candidatos taxonômicos fazem diferença na identificação visual de espécies.",
    categorySlug: "identificacao-de-plantas",
    tags: ["identificação", "fotografia botânica", "Pl@ntNet", "taxonomia"],
    coverImage: "/images/hero-canopy.jpg",
    coverAlt: "Folhagem verde sob luz natural difusa ilustrando fotografia botânica em campo",
    published: true,
    publishedAt: "2026-12-10",
    updatedAt: "2026-12-20",
    readingMinutes: 6,
    authorName: "Equipe Editorial FolhaLab",
    authorRole: "Ciência Botânica & Tecnologia",
    sections: [
      {
        heading: "Por que nem toda foto permite identificar uma espécie",
        paragraphs: [
          "Modelos de visão computacional treinados com milhões de observações botânicas — como a infraestrutura aberta do Pl@ntNet — reconhecem padrões visuais de forma rápida, mas continuam dependentes da informação morfológica realmente visível na imagem.",
          "Quando uma fotografia mostra apenas plântulas muito distantes, folhas borradas ou forte contraluz, espécies de famílias diferentes podem parecer quase idênticas. Por isso, um score visual alto isolado nunca deve ser lido como certeza absoluta.",
        ],
      },
      {
        heading: "Caracteres que aumentam a confiabilidade visual",
        paragraphs: [
          "Sempre que possível, capture caracteres que ajudem a separar espécies aparentadas dentro do mesmo gênero ou família:",
        ],
        bullets: [
          "Superfície foliar nítida com nervura central, nervuras secundárias e textura visíveis.",
          "Margens e ápice da folha em foco (inteiras, serreadas, lobadas ou onduladas).",
          "Disposição das folhas no caule (filotaxia alterna, oposta ou em roseta basal).",
          "Estruturas reprodutivas como flores, inflorescências ou frutos, quando presentes.",
        ],
      },
      {
        heading: "Como interpretar candidatos alternativos e margem de confiança",
        paragraphs: [
          "Em sistemas responsáveis de identificação botânica, o resultado deve apresentar não apenas o primeiro candidato, mas também os candidatos alternativos e a diferença entre suas pontuações visuais.",
          "Quando dois candidatos aparecem próximos ou quando a hipótese informada pelo cultivador diverge do resultado visual, a recomendação correta é tratar a identificação como provável ou inconclusiva e registrar novos ângulos da planta.",
        ],
        callout: {
          title: "Boa prática científica",
          body: "Separe sempre o score retornado pelo classificador visual da probabilidade real de acerto: um número bruto sem calibração empírica mede apenas similaridade relativa entre os candidatos da base.",
        },
      },
    ],
    references: [
      {
        label: "Pl@ntNet API & Citizen Science Botanical Identification",
        organization: "Pl@ntNet Consortium",
        url: "https://my.plantnet.org/",
      },
      {
        label: "GBIF Backbone Taxonomy",
        organization: "Global Biodiversity Information Facility (GBIF)",
        url: "https://www.gbif.org/dataset/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c",
      },
    ],
  },
  {
    slug: "o-que-observar-na-morfologia-de-uma-folha",
    title: "O que observar na morfologia de uma folha: guia prático de campo",
    seoTitle: "O que observar na morfologia de uma folha: nervuras, margens e filotaxia",
    metaDescription:
      "Guia objetivo de morfologia foliar: aprenda a observar formato do limbo, tipo de nervação, margens, base, ápice e disposição das folhas para diferenciar espécies.",
    excerpt:
      "Nervuras, margens, filotaxia e textura superficial são os principais marcadores visuais usados por botânicos para distinguir espécies vegetais semelhantes.",
    categorySlug: "morfologia-vegetal",
    tags: ["morfologia", "folhas", "nervação", "filotaxia"],
    coverImage: "/images/feature-morphology.jpg",
    coverAlt: "Fotografia macro de folha verde evidenciando nervura central, nervuras secundárias e margens",
    published: true,
    publishedAt: "2026-12-12",
    updatedAt: "2026-12-20",
    readingMinutes: 7,
    authorName: "Equipe Editorial FolhaLab",
    authorRole: "Ciência Botânica & Tecnologia",
    sections: [
      {
        heading: "Folha simples ou folha composta?",
        paragraphs: [
          "O primeiro passo na observação morfológica é distinguir uma folha simples (lâmina contínua presa ao pecíolo) de uma folha composta (dividida em folíolos ao longo de uma raque). O indicador anatômico confiável é a presença da gema axilar na base do pecíolo — nunca na base de folíolos individuais.",
        ],
      },
      {
        heading: "Cinco atributos foliares essenciais para fotografar e anotar",
        paragraphs: [
          "Ao examinar uma folha ou preparar um relatório botânico no FolhaLab, observe estes cinco elementos em ordem sistemática:",
        ],
        bullets: [
          "Formato do limbo: lanceolado, ovado, elíptico, cordiforme, linear ou peltado.",
          "Margem foliar: inteira (lisa), serreada, crenada, dentada ou lobada.",
          "Nervação: peninérvea (nervura central com ramificações laterais), paralelinérvea (comum em monocotiledôneas) ou palminérvea.",
          "Superfície e indumento: glabra (lisa), cerosa, pilosa/pubescente ou coriácea.",
          "Filotaxia: disposição alterna, oposta, verticilada ou em roseta basal.",
        ],
      },
      {
        heading: "Morfologia na diferenciação de espécies parecidas",
        paragraphs: [
          "Muitas hortaliças e plantas ornamentais jovens compartilham coloração verde semelhante, mas diferem claramente na textura da lâmina, na ondulação da margem e no padrão de nervação. Registrar esses detalhes em foco permite confrontar hipóteses visuais contra descrições taxonômicas oficiais como o Plants of the World Online (Kew).",
        ],
      },
    ],
    references: [
      {
        label: "Plants of the World Online (POWO)",
        organization: "Royal Botanic Gardens, Kew",
        url: "https://powo.science.kew.org/",
      },
      {
        label: "Flora e Funga do Brasil",
        organization: "Jardim Botânico do Rio de Janeiro",
        url: "https://floradobrasil.jbrj.gov.br/",
      },
    ],
  },
  {
    slug: "por-que-fotografar-a-planta-inteira-e-tambem-suas-folhas",
    title: "Por que fotografar a planta inteira e também suas folhas na análise botânica?",
    seoTitle: "Por que enviar duas fotografias (detalhe e visão geral) na análise botânica",
    metaDescription:
      "Descubra por que o protocolo de dupla fotografia (detalhe foliar + visão geral) reduz falsos positivos taxonômicos e melhora a triagem fitossanitária.",
    excerpt:
      "Uma única foto raramente reúne textura foliar nítida e arquitetura completa da planta. Entenda a complementaridade entre Fotografia A e Fotografia B.",
    categorySlug: "guias-e-tutoriais",
    tags: ["dupla fotografia", "guia prático", "enquadramento", "FolhaLab"],
    coverImage: "/images/feature-cultivation.jpg",
    coverAlt: "Plantas cultivadas em estufa iluminada ilustrando enquadramento geral e contexto ambiental",
    published: true,
    publishedAt: "2026-12-14",
    updatedAt: "2026-12-20",
    readingMinutes: 5,
    authorName: "Equipe Editorial FolhaLab",
    authorRole: "Ciência Botânica & Tecnologia",
    sections: [
      {
        heading: "O limite de uma fotografia única",
        paragraphs: [
          "Quando você aproxima muito a câmera de uma folha, ganha nitidez sobre manchas, nervuras e possíveis pragas, mas perde o porte da planta, a disposição das folhas no caule e a distribuição dos sintomas (se afetam folhas velhas da base ou brotações novas no topo).",
          "No sentido inverso, uma foto aberta da planta inteira revela porte e contexto de cultivo, mas costuma deixar microlesões, margens foliares e detalhes de nervação fora de resolução útil.",
        ],
      },
      {
        heading: "O papel complementar das duas fotografias no FolhaLab",
        paragraphs: [
          "Por essa razão, o fluxo guiado do FolhaLab solicita sempre duas imagens da mesma planta:",
        ],
        bullets: [
          "Fotografia A (Detalhamento): superfície foliar em foco, nervuras, margens, clorose, necroses ou sinais aparentes de pragas.",
          "Fotografia B (Visão geral): planta inteira, arquitetura do caule, idade relativa das folhas afetadas, vaso ou canteiro e exposição luminosa aparente.",
        ],
      },
      {
        heading: "Cuidados rápidos antes de enviar",
        paragraphs: [
          "Prefira luz natural difusa (evite flash direto, que gera reflexo branco sobre folhas cerosas), segure o celular firme por um segundo após tocar na folha para travar o foco e verifique se as duas fotografias mostram realmente o mesmo indivíduo vegetal.",
        ],
      },
    ],
    references: [
      {
        label: "Pl@ntNet Multi-Organ Identification Methodology",
        organization: "Pl@ntNet / CIRAD / INRIA",
        url: "https://plantnet.org/",
      },
    ],
  },
  {
    slug: "diferencas-entre-deficiencia-nutricional-e-doencas-foliares",
    title: "Diferenças entre deficiência nutricional e doenças foliares: o que a foto mostra (e o que não mostra)",
    seoTitle: "Deficiência nutricional vs. doenças foliares: análise visual e limites",
    metaDescription:
      "Aprenda a distinguir padrões visuais de clorose nutricional e lesões de patógenos sem cair em diagnósticos precipitados, e saiba quando a análise laboratorial é indispensável.",
    excerpt:
      "Folha amarelada não significa automaticamente falta de nitrogênio. Veja como distribuição simétrica, idade foliar e evolução ajudam a formular hipóteses responsáveis.",
    categorySlug: "nutricao-vegetal",
    tags: ["nutrição vegetal", "clorose", "fitossanidade", "diagnóstico visual"],
    coverImage: "/images/hero-botanical.jpg",
    coverAlt: "Detalhes botânicos de folhas verdes para estudo de fisiologia e nutrição vegetal",
    published: true,
    publishedAt: "2026-12-16",
    updatedAt: "2026-12-20",
    readingMinutes: 8,
    authorName: "Equipe Editorial FolhaLab",
    authorRole: "Ciência Botânica & Tecnologia",
    sections: [
      {
        heading: "Por que o amarelecimento foliar exige cautela",
        paragraphs: [
          "Clorose (perda de coloração verde por redução de clorofila) é uma resposta fisiológica inespecífica. Ela pode decorrer de baixa disponibilidade ou bloqueio de nutrientes, excesso de água com baixa oxigenação radicular, estresse luminoso, senescência natural ou infecções vasculares e virais.",
        ],
      },
      {
        heading: "Padrões visuais que ajudam a separar hipóteses",
        paragraphs: [
          "Em fisiologia vegetal clássica, dois critérios observáveis auxiliam a triagem inicial antes de exames:",
        ],
        bullets: [
          "Simetria e gradiente: desordens nutricionais tendem a apresentar padrões mais regulares e distribuídos conforme a idade da folha; manchas fúngicas e bacterianas costumam ser assimétricas, com halos necróticos ou lesões pontuais.",
          "Mobilidade do nutriente no floema: deficiências de elementos móveis (como N, P, K e Mg) tendem a se manifestar primeiro em folhas mais velhas; elementos menos móveis (como Ca, Fe, B e Mn) costumam surgir primeiro em folhas jovens e meristemas.",
        ],
      },
      {
        heading: "O que nenhuma fotografia consegue medir",
        paragraphs: [
          "Uma fotografia nunca mede pH do solo, condutividade elétrica, teor químico de nutrientes ou umidade nas camadas profundas do substrato. Além disso, pH inadequado pode imitar deficiência nutricional mesmo quando o nutriente existe no solo.",
          "Por isso, recomendações sérias evitam prescrever dosagens de fertilizantes a partir de imagens isoladas e orientam a confirmação via análise de solo/foliar ou inspeção presencial.",
        ],
        callout: {
          title: "Regra de rigor do FolhaLab",
          body: "Todo indício nutricional observado em fotografia é apresentado como sintoma compatível ou hipótese sujeita à confirmação laboratorial — nunca como laudo definitivo.",
        },
      },
    ],
    references: [
      {
        label: "Embrapa — Informações Técnicas sobre Nutrição e Diagnose Foliar",
        organization: "Empresa Brasileira de Pesquisa Agropecuária (Embrapa)",
        url: "https://www.embrapa.br/",
      },
      {
        label: "EPPO Global Database — Plant Health & Diagnostics",
        organization: "European and Mediterranean Plant Protection Organization (EPPO)",
        url: "https://gd.eppo.int/",
      },
    ],
  },
  {
    slug: "como-funciona-a-identificacao-taxonomica-e-o-papel-do-gbif",
    title: "Como funciona a identificação taxonômica e qual é o papel real do GBIF",
    seoTitle: "Identificação taxonômica e o papel do GBIF na validação botânica",
    metaDescription:
      "Entenda a diferença entre classificação visual de imagens e validação nomenclatural no GBIF Backbone Taxonomy, incluindo nomes aceitos, sinônimos e hierarquia botânica.",
    excerpt:
      "O GBIF não analisa fotografias como classificador visual: ele valida nomes científicos aceitos, sinônimos e hierarquia taxonômica. Entenda como essas camadas se completam.",
    categorySlug: "botanica",
    tags: ["GBIF", "taxonomia", "nomenclatura", "sinônimos"],
    coverImage: "/images/hero-canopy.jpg",
    coverAlt: "Paisagem vegetal exuberante representando diversidade taxonômica de espécies botânicas",
    published: true,
    publishedAt: "2026-12-18",
    updatedAt: "2026-12-20",
    readingMinutes: 6,
    authorName: "Equipe Editorial FolhaLab",
    authorRole: "Ciência Botânica & Tecnologia",
    sections: [
      {
        heading: "Classificação visual vs. validação nomenclatural",
        paragraphs: [
          "Um erro conceitual frequente em plataformas de identificação é confundir o modelo que analisa os pixels da fotografia com a base de dados que valida a nomenclatura científica.",
          "O classificador visual (como Pl@ntNet) compara características ópticas da imagem contra um acervo fotográfico e produz espécies candidatas. Já o GBIF (Global Biodiversity Information Facility) atua na camada taxonômica: verifica se o nome científico retornado é um nome aceito (ACCEPTED), se é um sinônimo histórico, qual é sua família, gênero e identificador único (`taxonKey`).",
        ],
      },
      {
        heading: "Por que validar sinônimos e nomes populares importa",
        paragraphs: [
          "Na botânica, uma mesma espécie pode ter vários nomes populares regionais e sinônimos científicos publicados ao longo da história. Sem reconciliação nomenclatural, um usuário que digita um nome popular local ou um sinônimo antigo pode receber falsos alertas de divergência.",
        ],
        bullets: [
          "Normalização para o nome científico aceito segundo o GBIF Backbone Taxonomy.",
          "Resolução de sinônimos e nomes vernaculares para reconciliação com a hipótese do usuário.",
          "Base consistente para recuperar literatura científica específica da espécie correta.",
        ],
      },
    ],
    references: [
      {
        label: "GBIF Species API Documentation",
        organization: "Global Biodiversity Information Facility (GBIF)",
        url: "https://techdocs.gbif.org/en/openapi/v1/species",
      },
      {
        label: "International Code of Nomenclature for algae, fungi, and plants",
        organization: "IAPT",
        url: "https://www.iapt-taxon.org/nomen/main.php",
      },
    ],
  },
  {
    slug: "como-utilizar-inteligencia-artificial-na-botanica-com-rigor",
    title: "Como utilizar inteligência artificial na botânica com transparência e rigor científico",
    seoTitle: "Inteligência artificial na botânica: transparência, incerteza e análise multimodal",
    metaDescription:
      "Veja como combinar visão computacional, modelos multimodais e recuperação de literatura científica separando observações visuais, hipóteses e limitações.",
    excerpt:
      "A IA multimodal é uma aliada poderosa para organizar observações botânicas — desde que nunca invente certezas, fontes científicas ou medições impossíveis pela câmera.",
    categorySlug: "ia-aplicada-a-botanica",
    tags: ["IA multimodal", "ciência aberta", "incerteza", "morfologia"],
    coverImage: "/images/feature-morphology.jpg",
    coverAlt: "Detalhe foliar em alta definição simbolizando análise multimodal assistida por IA",
    published: true,
    publishedAt: "2026-12-19",
    updatedAt: "2026-12-20",
    readingMinutes: 6,
    authorName: "Equipe Editorial FolhaLab",
    authorRole: "Ciência Botânica & Tecnologia",
    sections: [
      {
        heading: "O papel correto da IA multimodal em uma análise vegetal",
        paragraphs: [
          "Modelos multimodais modernos conseguem descrever padrões morfológicos, relacionar duas fotografias complementares da mesma planta e estruturar hipóteses fitossanitárias a partir de literatura técnica recuperada.",
          "Entretanto, modelos generativos não devem substituir bases taxonômicas especializadas nem gerar laudos definitivos. Quando a IA opera sem contrato estruturado, tende a superestimar confiança ou confirmar vieses do usuário.",
        ],
      },
      {
        heading: "Quatro princípios de arquitetura para IA botânica confiável",
        paragraphs: [
          "No FolhaLab, a camada multimodal segue quatro salvaguardas arquiteturais explícitas:",
        ],
        bullets: [
          "Separação em 4 etapas: morfologia observável, alterações visíveis, hipóteses fitossanitárias com evidências contrárias e hipóteses nutricionais condicionadas à espécie.",
          "Independência entre a hipótese do usuário e a identificação visual, destacando divergências em vez de concordar artificialmente.",
          "Citação restrita a referências realmente recuperadas (anti-alucinação de bibliografia).",
          "Declaração explícita de fatores não verificáveis por fotografia e fallback degradado transparente quando provedores estão indisponíveis.",
        ],
      },
    ],
    references: [
      {
        label: "PubMed / NCBI E-utilities",
        organization: "National Library of Medicine (NIH)",
        url: "https://www.ncbi.nlm.nih.gov/books/NBK25501/",
      },
      {
        label: "Repositório Open Source FolhaLab",
        organization: "FolhaLab",
        url: "https://github.com/renancristianobn-del/Folha-lab",
      },
    ],
  },
];
