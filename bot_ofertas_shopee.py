"""
Bot de ofertas Shopee -> Telegram

Instalação:
    pip install requests python-dotenv

Crie um arquivo .env na mesma pasta com:
    SHOPEE_APP_ID=seu_app_id
    SHOPEE_SECRET=seu_secret
    TELEGRAM_TOKEN=token_do_botfather
    TELEGRAM_CHAT_ID=@seu_canal   (ou ID numérico do grupo)

Uso:
    python bot_ofertas_shopee.py
"""

import hashlib
import html
import json
import os
import random
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

load_dotenv()

# ---------------- CONFIGURAÇÃO ----------------
APP_ID = os.getenv("SHOPEE_APP_ID")
SECRET = os.getenv("SHOPEE_SECRET")
TG_TOKEN = os.getenv("TELEGRAM_TOKEN")
TG_CHAT = os.getenv("TELEGRAM_CHAT_ID")
# Opcional: seu chat privado com o bot, para receber cópias prontas p/ WhatsApp
TG_CHAT_WA = os.getenv("TELEGRAM_CHAT_ID_WHATSAPP")
# Nome público do seu grupo/canal no Telegram (o que vem depois de t.me/).
# Usado para montar o link de cada post e compartilhar no WhatsApp com foto.
TG_LINK_PUBLICO = os.getenv("TELEGRAM_LINK_PUBLICO", "ofc_ofertaser").lstrip("@")
PRODUTOS_WHATSAPP_POR_RODADA = 100  # cópias p/ WhatsApp por rodada (100 = todas)
# False = o botão "Enviar para o WhatsApp" manda o texto sem emojis (evita o "�").
# Se quiser testar com emojis, mude para True.
EMOJIS_NO_BOTAO_WHATSAPP = False

SHOPEE_URL = "https://open-api.affiliate.shopee.com.br/graphql"

DESCONTO_MINIMO = 20          # % mínimo de desconto
AVALIACAO_MINIMA = 4.5        # nota mínima (0 a 5)
VENDAS_MINIMAS = 100          # mínimo de vendas
INTERVALO_ENTRE_POSTS = int(os.getenv("INTERVALO_ENTRE_POSTS", "60"))  # segundos entre posts
INTERVALO_ENTRE_RODADAS = 30 * 60  # segundos (30 min)
# Quantos produtos postar de CADA categoria em cada rodada (os mais vendidos)
PRODUTOS_POR_CATEGORIA = 5

# Quantas categorias entram em CADA rodada (sorteadas entre todas as abaixo).
# Com 4 categorias x 5 produtos = 20 ofertas por rodada. Em poucos dias todas
# as categorias aparecem, então o canal fica variado para públicos diferentes.
CATEGORIAS_POR_RODADA = 4

# Cada categoria tem:
#   "buscar": palavras AMPLAS usadas para procurar os mais vendidos na Shopee
#   "termos": vocabulário que identifica a categoria pelo NOME do produto.
# O bot classifica cada produto pelo nome, então o rótulo do post sempre combina
# com o produto (um pen drive nunca aparece como "Moda"). Produtos que não se
# encaixam em nenhuma categoria são ignorados. Edite à vontade.
CATEGORIAS = {
    "🏠 Casa e Decoração": {
        "buscar": ["decoração", "organizador", "banheiro", "quarto"],
        "termos": ["decoracao", "organizador", "cesto", "prateleira", "tapete", "cortina",
                   "almofada", "lencol", "cobertor", "toalha", "travesseiro", "luminaria",
                   "abajur", "quadro", "vaso", "espelho", "gancho", "banheiro", "sapateira",
                   "cabide", "varal", "lixeira", "edredom", "colcha", "manta", "rodo",
                   "vassoura", "aspirador", "limpeza", "fita dupla face", "nicho", "chuveiro"],
    },
    "🍳 Cozinha": {
        "buscar": ["cozinha", "utensílios cozinha", "air fryer", "panela"],
        "termos": ["cozinha", "panela", "frigideira", "air fryer", "fritadeira", "liquidificador",
                   "batedeira", "cafeteira", "garrafa", "copo", "caneca", "marmita", "pote",
                   "talher", "prato", "tabua", "ralador", "espremedor", "assadeira", "forma",
                   "sanduicheira", "chaleira", "termica", "processador", "mixer", "escorredor",
                   "utensilio", "cozedor", "tempero", "faca"],
    },
    "📱 Celulares e Acessórios": {
        "buscar": ["celular", "capinha", "carregador", "fone bluetooth"],
        "termos": ["celular", "smartphone", "capinha", "pelicula", "carregador", "cabo usb",
                   "cabo tipo c", "fone", "headset", "airpods", "bluetooth", "power bank",
                   "suporte celular", "smartwatch", "relogio inteligente", "tws", "earphone",
                   "iphone", "samsung", "xiaomi", "gimbal"],
    },
    "💻 Informática e Eletrônicos": {
        "buscar": ["informática", "eletrônicos", "mouse", "teclado"],
        "termos": ["notebook", "computador", "mouse", "teclado", "pen drive", "pendrive", "otg",
                   "cartao de memoria", "micro sd", "hd externo", "ssd", "monitor", "webcam",
                   "roteador", "hub usb", "adaptador", "tv box", "caixa de som", "camera",
                   "lampada inteligente", "projetor", "tablet", "flash drive", "wifi", "led rgb"],
    },
    "👟 Calçados": {
        "buscar": ["tênis", "sandália", "chinelo", "sapato"],
        "termos": ["tenis", "sandalia", "chinelo", "sapato", "bota", "rasteirinha", "sapatilha",
                   "papete", "calcado", "crocs", "havaianas", "salto", "mocassim"],
    },
    "👗 Moda Feminina": {
        "buscar": ["moda feminina", "vestido", "blusa feminina", "bolsa feminina"],
        "termos": ["feminin", "vestido", "blusa", "saia", "legging", "calcinha", "sutia",
                   "biquini", "maio", "cropped", "body", "bolsa", "bolsinha", "brinco", "colar",
                   "pulseira", "anel", "bijuteria", "lenco", "camisola", "tomara que caia"],
    },
    "👔 Moda Masculina": {
        "buscar": ["moda masculina", "camiseta masculina", "bermuda", "cueca"],
        "termos": ["masculin", "camiseta", "camisa", "bermuda", "cueca", "bone", "jaqueta",
                   "moletom", "regata", "boxer", "polo", "carteira", "short", "meia", "meias"],
    },
    "💄 Beleza e Cuidados": {
        "buscar": ["beleza", "maquiagem", "skincare", "cabelo"],
        "termos": ["maquiagem", "batom", "po compacto", "rimel", "sombra", "esmalte", "unha",
                   "perfume", "hidratante", "creme", "shampoo", "condicionador", "cabelo",
                   "secador", "chapinha", "escova", "skincare", "serum", "protetor solar",
                   "necessaire", "pincel", "esponja", "sabonete", "desodorante", "barbeador",
                   "depilador", "sobrancelha", "cilios", "cosmetico", "beleza"],
    },
    "💪 Fitness e Bem-Estar": {
        "buscar": ["fitness", "academia", "suplemento", "massageador"],
        "termos": ["fitness", "academia", "treino", "halter", "elastico", "corda de pular", "yoga",
                   "whey", "creatina", "suplemento", "massageador", "coqueteleira", "squeeze",
                   "faixa elastica", "termometro", "oximetro", "pilates", "abdominal"],
    },
    "👶 Bebê e Infantil": {
        "buscar": ["bebê", "infantil", "criança", "mamadeira"],
        "termos": ["bebe", "infantil", "crianca", "mamadeira", "chupeta", "fralda", "mordedor",
                   "enxoval", "naninha", "kids", "menino", "menina"],
    },
    "🧸 Brinquedos e Games": {
        "buscar": ["brinquedo", "games", "jogo", "pelúcia"],
        "termos": ["brinquedo", "boneca", "lego", "bloco de montar", "pelucia", "quebra cabeca",
                   "jogo", "game", "videogame", "console", "joystick", "nintendo", "ps4", "ps5",
                   "xbox", "tabuleiro", "slime", "pop it", "fidget", "massinha", "controle"],
    },
    "🚗 Automotivo e Motos": {
        "buscar": ["automotivo", "carro", "moto", "capacete"],
        "termos": ["carro", "automotivo", "veicular", "moto", "motocicleta", "capacete", "pneu",
                   "volante", "retrovisor", "parabrisa", "farol", "bagageiro", "cera automotiva"],
    },
    "🐶 Pet": {
        "buscar": ["pet", "cachorro", "gato", "ração"],
        "termos": ["pet", "cachorro", "cao", "gato", "racao", "coleira", "petisco", "comedouro",
                   "arranhador", "peitoral", "caixa de areia", "bebedouro pet"],
    },
    "🔧 Ferramentas e Jardim": {
        "buscar": ["ferramentas", "parafusadeira", "furadeira", "jardim"],
        "termos": ["ferramenta", "furadeira", "parafusadeira", "chave de fenda", "alicate",
                   "martelo", "trena", "broca", "serra", "fita isolante", "jardinagem", "jardim",
                   "mangueira", "irrigacao", "extensao", "multimetro", "solda", "lanterna"],
    },
    "📚 Papelaria e Escritório": {
        "buscar": ["papelaria", "escritório", "caderno", "mochila"],
        "termos": ["papelaria", "caderno", "caneta", "lapis", "agenda", "planner", "marca texto",
                   "estojo", "mochila", "escritorio", "adesivo", "etiqueta", "post it",
                   "calculadora", "impressora", "papel", "tesoura", "canetinha"],
    },
    "🍫 Mercado e Bebidas": {
        "buscar": ["alimentos", "chocolate", "café", "snack"],
        "termos": ["alimento", "chocolate", "cafe", "snack", "biscoito", "bala", "cha", "suco",
                   "bebida", "cereal", "granola", "mel", "azeite", "molho", "doce", "salgadinho"],
    },
}


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para comparar nomes de produtos."""
    t = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def _compilar(termo: str):
    t = re.escape(normalizar(termo))
    # termos curtos: palavra inteira (com plural); longos: início de palavra
    return re.compile(rf"\b{t}s?\b" if len(termo) <= 4 else rf"\b{t}")


_PADROES = {nome: [_compilar(t) for t in cfg["termos"]] for nome, cfg in CATEGORIAS.items()}


def classificar(nome_produto: str):
    """Categoria que melhor combina com o NOME do produto (None se nenhuma)."""
    n = normalizar(nome_produto)
    melhor, melhores_pontos = None, 0
    for categoria, padroes in _PADROES.items():
        pontos = sum(1 for p in padroes if p.search(n))
        if pontos > melhores_pontos:
            melhor, melhores_pontos = categoria, pontos
    return melhor

# Quantas páginas de resultados buscar por palavra (mais páginas = mais variedade
# e menos chance de repetir os mesmos produtos nos próximos dias).
PAGINAS_POR_BUSCA = 2

# Produtos cujo NOME tenha qualquer uma destas palavras são ignorados.
# Acrescente o que você não quer no canal (ex.: "capinha", "suplemento"...).
PALAVRAS_BLOQUEADAS = [
    "vibrador", "erótico", "erotico", "sexshop", "lubrificante íntimo",
    "cigarro eletrônico", "vape", "narguilé", "narguile",
]

ARQUIVO_POSTADOS = Path("postados.json")

# Trava: se já enviou ofertas há menos de X minutos, pula a rodada.
# (0 = desligada). No GitHub Actions é ligada só nas execuções agendadas.
MIN_MINUTOS_ENTRE_ENVIOS = int(os.getenv("MIN_MINUTOS_ENTRE_ENVIOS", "0"))
ARQUIVO_ULTIMO_ENVIO = Path("ultimo_envio.json")


# ---------------- SHOPEE ----------------
def assinar_e_chamar(query: str) -> dict:
    """Envia uma requisição GraphQL assinada (SHA256) para a API de afiliados."""
    payload = json.dumps({"query": query}, separators=(",", ":"))
    timestamp = str(int(time.time()))
    base = f"{APP_ID}{timestamp}{payload}{SECRET}"
    assinatura = hashlib.sha256(base.encode("utf-8")).hexdigest()

    headers = {
        "Content-Type": "application/json",
        "Authorization": (
            f"SHA256 Credential={APP_ID}, Timestamp={timestamp}, Signature={assinatura}"
        ),
    }
    r = requests.post(SHOPEE_URL, data=payload, headers=headers, timeout=30)
    r.raise_for_status()
    dados = r.json()
    if "errors" in dados:
        raise RuntimeError(f"Erro da API Shopee: {dados['errors']}")
    return dados


def buscar_produtos(palavra_chave: str = "", pagina: int = 1, limite: int = 30) -> list:
    # sortType: 1=relevância, 2=mais vendidos, 3=preço asc, 4=preço desc, 5=maior comissão
    filtro_kw = f'keyword: "{palavra_chave}",' if palavra_chave else ""
    query = f"""
    {{
      productOfferV2(
        {filtro_kw}
        sortType: 2,
        page: {pagina},
        limit: {limite}
      ) {{
        nodes {{
          itemId
          productName
          imageUrl
          priceMin
          priceMax
          priceDiscountRate
          ratingStar
          sales
          commissionRate
          shopName
          offerLink
        }}
      }}
    }}
    """
    dados = assinar_e_chamar(query)
    return dados["data"]["productOfferV2"]["nodes"]


def nome_bloqueado(nome: str) -> bool:
    nome = (nome or "").lower()
    return any(palavra.lower() in nome for palavra in PALAVRAS_BLOQUEADAS)


def filtrar(produtos: list, ja_postados: set) -> list:
    aprovados = []
    for p in produtos:
        try:
            if str(p["itemId"]) in ja_postados:
                continue
            if nome_bloqueado(p.get("productName", "")):
                continue
            if float(p.get("priceDiscountRate") or 0) < DESCONTO_MINIMO:
                continue
            if float(p.get("ratingStar") or 0) < AVALIACAO_MINIMA:
                continue
            if int(p.get("sales") or 0) < VENDAS_MINIMAS:
                continue
            aprovados.append(p)
        except (ValueError, TypeError):
            continue
    return aprovados


# ---------------- HISTÓRICO ----------------
def carregar_postados() -> set:
    if ARQUIVO_POSTADOS.exists():
        return set(json.loads(ARQUIVO_POSTADOS.read_text()))
    return set()


def salvar_postados(ids: set) -> None:
    ARQUIVO_POSTADOS.write_text(json.dumps(sorted(ids)))


# ---------------- TELEGRAM ----------------
def formatar_preco(valor) -> str:
    try:
        v = float(valor)
        return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (ValueError, TypeError):
        return "—"


def montar_legenda(p: dict) -> str:
    nome = html.escape(p["productName"][:120])
    taxa = float(p.get("priceDiscountRate") or 0)
    desconto = int(taxa)
    preco_atual = float(p["priceMin"])
    preco = formatar_preco(preco_atual)
    # A API não informa o preço original: calculamos a partir do desconto
    if 0 < taxa < 100:
        preco_antes = formatar_preco(preco_atual / (1 - taxa / 100))
    else:
        preco_antes = None
    link = p["offerLink"]
    nota = p.get("ratingStar", "")
    vendas = p.get("sales", "")

    linha_preco = (
        f"❌ De <s>{preco_antes}</s>\n✅ Por apenas <b>{preco}</b>\n"
        if preco_antes
        else f"💰 Por apenas <b>{preco}</b>\n"
    )

    categoria = p.get("_categoria")
    cabecalho = f"<b>{html.escape(categoria)}</b>\n" if categoria else ""

    return (
        f"{cabecalho}🔥 <b>{nome}</b>\n\n"
        f"{linha_preco}"
        f"📉 {desconto}% OFF\n"
        f"⭐ Nota {nota} | 🛒 {vendas} vendidos\n\n"
        f"👉 <a href=\"{link}\">Ver oferta na Shopee</a>\n\n"
        f"<i>Link de afiliado. Preços e estoque podem mudar a qualquer momento.</i>"
    )


def botao_oferta(p: dict) -> str:
    """Botão clicável abaixo da mensagem (formato JSON exigido pelo Telegram)."""
    return json.dumps({
        "inline_keyboard": [[{"text": "🛒 Ver oferta na Shopee", "url": p["offerLink"]}]]
    })


def link_compartilhar_whatsapp(p: dict):
    """Link que abre o WhatsApp com o link do post no Telegram (que mostra a foto e
    o texto com emojis na prévia) + o link de afiliado logo abaixo."""
    link_post = p.get("_link_post")
    if not link_post:
        return None
    texto = f"{link_post}\n\nCompre aqui: {p['offerLink']}"
    return "https://api.whatsapp.com/send?text=" + quote(texto, safe="")


def botoes_post_canal(p: dict) -> str:
    linhas = [[{"text": "🛒 Ver oferta na Shopee", "url": p["offerLink"]}]]
    link_wa = link_compartilhar_whatsapp(p)
    if link_wa:
        linhas.append([{"text": "📲 Compartilhar no WhatsApp", "url": link_wa}])
    return json.dumps({"inline_keyboard": linhas})


def postar_telegram(p: dict) -> bool:
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendPhoto"
    resp = requests.post(
        url,
        data={
            "chat_id": TG_CHAT,
            "photo": p["imageUrl"],
            "caption": montar_legenda(p),
            "parse_mode": "HTML",
            "reply_markup": botao_oferta(p),
        },
        timeout=30,
    )
    if not resp.ok:
        print(f"Falha ao postar {p['itemId']}: {resp.text}")
        return False

    # Agora que o post existe, sabemos o link dele: acrescenta o botão de compartilhar
    if TG_LINK_PUBLICO:
        try:
            message_id = resp.json()["result"]["message_id"]
            p["_link_post"] = f"https://t.me/{TG_LINK_PUBLICO}/{message_id}"
            edit = requests.post(
                f"https://api.telegram.org/bot{TG_TOKEN}/editMessageReplyMarkup",
                data={"chat_id": TG_CHAT, "message_id": message_id,
                      "reply_markup": botoes_post_canal(p)},
                timeout=30,
            )
            if not edit.ok:
                print(f"Não consegui adicionar o botão de compartilhar: {edit.text}")
        except (KeyError, ValueError, requests.RequestException) as e:
            print(f"Botão de compartilhar não adicionado: {e}")
    return True


# ---------------- CÓPIA PARA WHATSAPP (manual) ----------------
def montar_texto_whatsapp(p: dict, nome_max: int = 120) -> str:
    """Texto no formato do WhatsApp: *negrito*, ~riscado~."""
    nome = p["productName"][:nome_max]
    for simbolo in "*_~":
        nome = nome.replace(simbolo, "")

    taxa = float(p.get("priceDiscountRate") or 0)
    preco_atual = float(p["priceMin"])
    preco = formatar_preco(preco_atual)

    if 0 < taxa < 100:
        antes = formatar_preco(preco_atual / (1 - taxa / 100))
        linha_preco = f"❌ De ~{antes}~\n✅ Por apenas *{preco}*\n"
    else:
        linha_preco = f"💰 Por apenas *{preco}*\n"

    return (
        f"🔥 *{nome}*\n\n"
        f"{linha_preco}"
        f"📉 {int(taxa)}% OFF\n"
        f"⭐ Nota {p.get('ratingStar', '')} | 🛒 {p.get('sales', '')} vendidos\n\n"
        f"👉 Compre aqui: {p['offerLink']}"
    )


def remover_emojis(texto: str) -> str:
    """Tira emojis e arruma os espaços que sobram."""
    texto = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]", "", texto)
    texto = re.sub(r"(?m)^ +", "", texto)   # espaço no início das linhas
    texto = re.sub(r" {2,}", " ", texto)    # espaços duplos
    return texto.strip()


def texto_para_copiar(p: dict) -> str:
    """Texto completo com emojis. O botão de copiar do Telegram aceita até 256
    caracteres, então o nome do produto é encurtado se for preciso."""
    for tamanho in (120, 80, 60, 45, 30, 15, 0):
        texto = montar_texto_whatsapp(p, tamanho)
        if len(texto.encode("utf-16-le")) // 2 <= 250:
            return texto
    return texto


def botao_copia_whatsapp(p: dict) -> str:
    """Botões: abrir o WhatsApp com a mensagem pronta + ver a oferta."""
    # O Telegram aceita links de até ~2000 caracteres; encurta o nome se precisar
    for tamanho in (120, 80, 50, 30):
        texto = montar_texto_whatsapp(p, tamanho)
        if not EMOJIS_NO_BOTAO_WHATSAPP:
            texto = remover_emojis(texto)
        link_wa = "https://api.whatsapp.com/send?text=" + quote(texto, safe="")
        if len(link_wa) <= 2000:
            break
    link_foto = link_compartilhar_whatsapp(p)
    return json.dumps({
        "inline_keyboard": [
            [{"text": "📋 Copiar texto (com ❌ ✅)",
              "copy_text": {"text": texto_para_copiar(p)}}],
            [{"text": "📲 Compartilhar no WhatsApp (com foto)", "url": link_foto}]
            if link_foto else
            [{"text": "📲 Abrir WhatsApp (sem foto/emojis)", "url": link_wa}],
            [{"text": "🛒 Ver oferta na Shopee", "url": p["offerLink"]}],
        ]
    })


def enviar_copia_whatsapp(p: dict) -> None:
    """Manda foto + texto (sem formatação do Telegram) para o seu chat privado."""
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendPhoto"
    resp = requests.post(
        url,
        data={
            "chat_id": TG_CHAT_WA,
            "photo": p["imageUrl"],
            "caption": montar_texto_whatsapp(p),
            "reply_markup": botao_copia_whatsapp(p),
        },
        timeout=30,
    )
    if not resp.ok:
        print(f"Falha na cópia p/ WhatsApp {p['itemId']}: {resp.text}")


# ---------------- LOOP PRINCIPAL ----------------
def enviou_recentemente() -> bool:
    if MIN_MINUTOS_ENTRE_ENVIOS <= 0 or not ARQUIVO_ULTIMO_ENVIO.exists():
        return False
    try:
        ultimo = json.loads(ARQUIVO_ULTIMO_ENVIO.read_text())["ts"]
    except (ValueError, KeyError):
        return False
    return (time.time() - ultimo) < MIN_MINUTOS_ENTRE_ENVIOS * 60


def rodada() -> None:
    if enviou_recentemente():
        print("Já houve envio recente; pulando esta rodada.")
        return
    postados = carregar_postados()
    enviados = 0

    # Sorteia as categorias desta rodada
    escolhidas = random.sample(list(CATEGORIAS), min(CATEGORIAS_POR_RODADA, len(CATEGORIAS)))
    print("Categorias desta rodada:", ", ".join(escolhidas))

    # Busca os mais vendidos de todas as palavras das categorias sorteadas
    pool, vistos = [], set()
    for categoria in escolhidas:
        for kw in CATEGORIAS[categoria]["buscar"]:
            for pagina in range(1, PAGINAS_POR_BUSCA + 1):
                try:
                    resultado = buscar_produtos(kw, pagina)
                except Exception as e:
                    print(f"Erro ao buscar '{kw}' (página {pagina}): {e}")
                    break
                if not resultado:
                    break
                for p in filtrar(resultado, postados):
                    if p["itemId"] not in vistos:
                        vistos.add(p["itemId"])
                        pool.append(p)

    # Classifica cada produto pelo NOME e separa por categoria
    por_categoria = {c: [] for c in escolhidas}
    sem_categoria = 0
    for p in pool:
        categoria = classificar(p["productName"])
        if categoria in por_categoria:
            p["_categoria"] = categoria
            por_categoria[categoria].append(p)
        else:
            sem_categoria += 1
    print(f"{len(pool)} produtos encontrados; {sem_categoria} fora das categorias sorteadas.")

    for categoria, achados in por_categoria.items():
        # Os mais vendidos primeiro
        achados.sort(key=lambda p: int(p.get("sales") or 0), reverse=True)

        postados_na_categoria = 0
        for p in achados:
            if postados_na_categoria >= PRODUTOS_POR_CATEGORIA:
                break
            if postar_telegram(p):
                postados.add(str(p["itemId"]))
                salvar_postados(postados)
                enviados += 1
                postados_na_categoria += 1
                if TG_CHAT_WA and enviados <= PRODUTOS_WHATSAPP_POR_RODADA:
                    enviar_copia_whatsapp(p)
                print(f"Postado [{categoria}]: {p['productName'][:60]}")
                time.sleep(INTERVALO_ENTRE_POSTS)
        print(f"{categoria}: {postados_na_categoria} oferta(s) postada(s).")

    if enviados:
        ARQUIVO_ULTIMO_ENVIO.write_text(json.dumps({"ts": time.time()}))
    print(f"Rodada concluída: {enviados} oferta(s) postada(s).")


if __name__ == "__main__":
    faltando = [k for k, v in {
        "SHOPEE_APP_ID": APP_ID, "SHOPEE_SECRET": SECRET,
        "TELEGRAM_TOKEN": TG_TOKEN, "TELEGRAM_CHAT_ID": TG_CHAT,
    }.items() if not v]
    if faltando:
        raise SystemExit(f"Defina no .env: {', '.join(faltando)}")

    if os.getenv("RODAR_UMA_VEZ"):
        # Modo GitHub Actions: executa uma rodada e encerra
        rodada()
    else:
        while True:
            rodada()
            time.sleep(INTERVALO_ENTRE_RODADAS)
