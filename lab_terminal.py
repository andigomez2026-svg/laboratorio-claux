#!/usr/bin/env python3
"""Motor del Laboratorio Claux (también funciona solo:  python lab_terminal.py).
Necesita:  python -m pip install torch tokenizers"""
import getpass, json, math, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request
from array import array

NVIDIA = "https://integrate.api.nvidia.com/v1"
OLLAMA = "http://localhost:11434/v1"
ESPECIALES = ["<|fin|>", "<|usuario|>", "<|claux|>"]  # ids 0, 1, 2

datos = [("hola", "hola, que gusto verte"), ("como estas", "muy bien, gracias. y tu?"),
         ("como te llamas", "me llamo claux"), ("quien te creo", "me creaste tu desde cero"),
         ("adios", "adios, hasta luego"), ("gracias", "de nada")]
carpeta = "mi_ia"
ajustes = {"contexto": 256, "lote": 16, "longitud": 300, "temperatura": 0.7, "mezcla": 0.3, "cpu": False,
           "lr": 0.0, "topk": 40, "autoguardar": 500}
perdidas_guardadas = []   # (paso, pérdida, validación)
modelo = None
tok = None
info = {}
api = {"url": NVIDIA, "clave": os.environ.get("NVIDIA_API_KEY", ""), "modelo": ""}
historial = []
al_paso = None      # la pantalla los usa para mostrar todo en vivo
al_generar = None


def ruta(nombre):
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, nombre)


def limpiar(t):
    return " ".join(t.lower().replace("¿", "").replace("¡", "").split())


def tamano_corpus():
    p = os.path.join(carpeta, "corpus.txt")
    return os.path.getsize(p) / 1e6 if os.path.exists(p) else 0.0


def anadir(lineas):
    vistos, n = set(datos), 0
    for l in lineas:
        p = tuple(limpiar(x) for x in str(l).split("|"))
        if len(p) == 2 and all(p) and p not in vistos:
            datos.append(p)
            vistos.add(p)
            n += 1
    return n


# ---------- generador de texto (plantillas: mucho volumen, poca variedad de ideas) ----------
NOMBRES = "Ana Luis Maria Carlos Sofia Diego Lucia Jose Elena Pablo Carmen Mateo Valeria Hugo Irene Bruno".split()
LUGARES = ["el bosque", "la playa", "la ciudad", "una montaña", "un pueblo", "el mercado", "la escuela",
           "una isla", "el desierto", "una biblioteca", "el puerto", "un jardin", "la estacion"]
COSAS = ["una llave", "un mapa", "un libro", "una carta", "una lampara", "un reloj", "una semilla",
         "una piedra azul", "un cuaderno", "una brujula", "una caja", "una foto"]
ANIMALES = {"el perro": "ladra", "el gato": "maulla", "la vaca": "muge", "el leon": "ruge", "el pajaro": "canta",
            "el lobo": "aulla", "la oveja": "bala", "el caballo": "relincha", "la rana": "croa"}
CAPITALES = {"españa": "madrid", "francia": "paris", "italia": "roma", "japon": "tokio", "peru": "lima",
             "chile": "santiago", "cuba": "la habana", "el salvador": "san salvador", "colombia": "bogota",
             "argentina": "buenos aires", "egipto": "el cairo", "portugal": "lisboa", "alemania": "berlin"}
OPUESTOS = [("grande", "pequeño"), ("alto", "bajo"), ("frio", "caliente"), ("rapido", "lento"),
            ("claro", "oscuro"), ("nuevo", "viejo"), ("lleno", "vacio"), ("fuerte", "debil"), ("dia", "noche")]
SENTIR = ["alegria", "calma", "curiosidad", "sorpresa", "esperanza", "nostalgia"]


def frase():
    n, m, l, c, s = (random.choice(NOMBRES), random.choice(NOMBRES), random.choice(LUGARES),
                     random.choice(COSAS), random.choice(SENTIR))
    a, b = random.randint(0, 999), random.randint(1, 99)

    def charla(q, r):
        return f"<|usuario|>{q}<|claux|>{r}"

    return random.choice([
        lambda: charla(f"cuanto es {a} mas {b}", f"{a} mas {b} es {a+b}"),
        lambda: charla(f"capital de {(p := random.choice(list(CAPITALES)))}", f"la capital de {p} es {CAPITALES[p]}"),
        lambda: charla(f"como hace {(x := random.choice(list(ANIMALES)))}", f"{x} {ANIMALES[x]}"),
        lambda: charla(f"lo contrario de {(o := random.choice(OPUESTOS))[0]}", f"lo contrario de {o[0]} es {o[1]}"),
        lambda: charla(f"me llamo {n.lower()}", f"hola {n.lower()}, que gusto conocerte"),
        lambda: charla(f"cuentame algo de {n.lower()}", f"{n} fue a {l} y encontro {c}. sintio {s}."),
        lambda: f"Una mañana, {n} camino hasta {l}. Alli encontro {c} y sintio {s}. "
                f"Mas tarde se la enseño a {m}, que quiso saber de donde venia. Juntos decidieron volver a {l}.",
        lambda: f"{m} escribio en su diario: hoy {n} me hablo de {c}. Dice que la vio en {l} hace {b} dias.",
        lambda: f"- ¿Has estado alguna vez en {l}? - pregunto {n}.\n- Solo una vez - respondio {m} -, "
                f"cuando buscaba {c}.",
        lambda: f"def sumar_{b}(x):\n    return x + {b}\n# sumar_{b}({a}) devuelve {a+b}",
    ])()


def generar_datos(n):
    """Escribe n textos en corpus.txt sin cargarlos en memoria."""
    n = max(0, min(int(n), 5_000_000))
    i = 0
    try:
        with open(ruta("corpus.txt"), "a", encoding="utf-8") as f:
            for i in range(1, n + 1):
                t = frase()
                f.write(t.replace("\n", "\\n") + "\n")
                if al_generar and (i % max(1, n // 200) == 0 or i == n):
                    al_generar(i, n, t)
    except KeyboardInterrupt:
        print("Parado.")
    print(f"Generados {i:,} textos. Corpus: {tamano_corpus():.1f} MB")
    return i


def libros(n=10):
    """Libros en español de dominio público (Proyecto Gutenberg)."""
    url = "https://gutendex.com/books/?languages=es&mime_type=text%2Fplain"
    n, hechos = min(int(n), 200), 0
    ya_ruta = ruta("libros.txt")
    ya = set(open(ya_ruta).read().split()) if os.path.exists(ya_ruta) else set()

    def bajar(u):
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "laboratorio-claux"}),
                                    timeout=60) as r:
            return r.read()

    try:
        while url and hechos < n:
            pagina = json.loads(bajar(url))
            for libro in pagina["results"]:
                enlace = next((v for k, v in libro["formats"].items() if k.startswith("text/plain")), None)
                if hechos >= n or not enlace or str(libro["id"]) in ya or libro.get("copyright"):
                    continue
                try:
                    t = bajar(enlace).decode("utf-8", errors="ignore")
                except OSError as e:
                    print("No pude bajar", libro["title"][:40], e)
                    continue
                ini = re.search(r"\*\*\* ?START OF.*?\*\*\*", t, re.S)
                fin = re.search(r"\*\*\* ?END OF", t)
                t = t[ini.end() if ini else 0:fin.start() if fin else len(t)]
                with open(ruta("corpus.txt"), "a", encoding="utf-8") as f:
                    for parrafo in re.split(r"\r?\n\s*\r?\n", t):
                        if parrafo.strip():
                            f.write(" ".join(parrafo.split()) + "\n")
                with open(ya_ruta, "a") as f:
                    f.write(f"{libro['id']}\n")
                hechos += 1
                print(f"Libro {hechos}/{n}: {libro['title'][:50]}  ({tamano_corpus():.1f} MB)")
                time.sleep(1)
            url = pagina.get("next")
    except KeyboardInterrupt:
        print("Parado.")
    print(f"{hechos} libros añadidos.")


def web(megas=100):
    """Texto web en español (FineWeb-2). Necesita: python -m pip install datasets"""
    try:
        from datasets import load_dataset
    except ImportError:
        return print("Falta la librería:  python -m pip install datasets")
    escrito, meta = 0, float(megas) * 1e6
    try:
        with open(ruta("corpus.txt"), "a", encoding="utf-8") as f:
            for fila in load_dataset("HuggingFaceFW/fineweb-2", "spa_Latn", split="train", streaming=True):
                t = " ".join(fila["text"].split())
                f.write(t + "\n")
                escrito += len(t)
                if al_generar:
                    al_generar(min(int(escrito), int(meta)), int(meta), t[:200])
                if escrito >= meta:
                    break
    except KeyboardInterrupt:
        print("Parado.")
    print(f"Corpus: {tamano_corpus():.1f} MB")


# ---------- modelo: transformer propio, con expertos (MoE) opcionales ----------
def bibliotecas():
    try:
        import torch, tokenizers
    except ImportError as e:
        raise RuntimeError(f"Falta {e.name}. Instala:  python -m pip install torch tokenizers")
    if ajustes["cpu"]:
        torch.set_num_threads(max(1, (os.cpu_count() or 2) // 2))  # núcleos físicos
        torch.set_flush_denormal(True)
        return torch, "cpu"
    return torch, "cuda" if torch.cuda.is_available() else "cpu"


def modo_cpu(activar):
    ajustes["cpu"] = activar
    if activar:
        ajustes.update(lote=8, contexto=128)
    else:
        ajustes.update(lote=16, contexto=256)
    if modelo is not None:
        modelo.to(bibliotecas()[1])
    print("Modo CPU", "ACTIVADO: lote 8, contexto 128 para modelos nuevos" if activar else "desactivado")


def construir():
    torch, disp = bibliotecas()
    nn, F = torch.nn, torch.nn.functional
    d, cabezas = info["ancho"], 4 if info["ancho"] < 256 else 8
    N, K = info["expertos"], info["activos"]

    def red():
        return nn.Sequential(nn.Linear(d, d * 4), nn.GELU(), nn.Linear(d * 4, d))

    class Expertos(nn.Module):
        """Cada token usa solo K de los N expertos."""
        def __init__(self):
            super().__init__()
            self.reparto = nn.Linear(d, N)
            self.expertos = nn.ModuleList(red() for _ in range(N))

        def forward(self, x):
            plano = x.reshape(-1, d)
            puntos = self.reparto(plano).float()
            valores, cuales = puntos.topk(K, dim=-1)
            pesos = valores.softmax(-1)
            salida = torch.zeros_like(plano)
            for e, experto in enumerate(self.expertos):
                fila, pos = (cuales == e).nonzero(as_tuple=True)
                if fila.numel():
                    parte = experto(plano[fila]) * pesos[fila, pos].unsqueeze(-1)
                    salida.index_add_(0, fila, parte.to(salida.dtype))
            uso = puntos.softmax(-1).mean(0)
            self.desequilibrio = (uso * uso).sum() * N - 1
            return salida.view_as(x)

    class Bloque(nn.Module):
        def __init__(self):
            super().__init__()
            self.n1, self.n2 = nn.LayerNorm(d), nn.LayerNorm(d)
            self.qkv, self.sal = nn.Linear(d, 3 * d), nn.Linear(d, d)
            self.ff = Expertos() if N else red()

        def forward(self, x):
            B, T, _ = x.shape
            q, k, v = self.qkv(self.n1(x)).view(B, T, 3, cabezas, d // cabezas).permute(2, 0, 3, 1, 4)
            a = F.scaled_dot_product_attention(q, k, v, is_causal=True)
            x = x + self.sal(a.transpose(1, 2).reshape(B, T, d))
            return x + self.ff(self.n2(x))

    class Claux(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Embedding(info["vocab"], d)
            self.pos = nn.Embedding(info["contexto"], d)
            self.bloques = nn.ModuleList(Bloque() for _ in range(info["capas"]))
            self.norm = nn.LayerNorm(d)
            for m in self.modules():
                if isinstance(m, (nn.Linear, nn.Embedding)):
                    nn.init.normal_(m.weight, std=0.02)

        def forward(self, x):
            y = self.emb(x) + self.pos(torch.arange(x.shape[1], device=x.device))
            for b in self.bloques:
                y = b(y)
            return F.linear(self.norm(y), self.emb.weight)

    return Claux().to(disp)


def lineas_corpus(maximo=None):
    p = os.path.join(carpeta, "corpus.txt")
    leido = 0
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="ignore") as f:
            for linea in f:
                yield linea.rstrip("\n").replace("\\n", "\n")
                leido += len(linea)
                if maximo and leido > maximo:
                    return


def textos_pares():
    return [f"<|usuario|>{q}<|claux|>{r}" for q, r in datos]


def crear(orden_="128 4"):
    global modelo, tok, info
    try:
        nums = [int(x) for x in str(orden_).lower().replace("x", " ").split()]
        ancho, capas, N, K = (nums + [0, 0])[:4]
        cabezas = 4 if ancho < 256 else 8
        assert ancho >= cabezas and ancho % cabezas == 0 and capas >= 1
        assert (N == 0 and K == 0) or 1 <= K <= N
    except (ValueError, AssertionError):
        return print("Uso: /crear ANCHO CAPAS [EXPERTOS ACTIVOS]. Ej: /crear 256 6 8 4 "
                     "(ancho múltiplo de 4, o de 8 desde 256)")
    bibliotecas()
    from tokenizers import Tokenizer, models, trainers, pre_tokenizers, decoders
    print("Creando el tokenizador...")
    tok = Tokenizer(models.BPE())
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.decoder = decoders.ByteLevel()
    entrenador = trainers.BpeTrainer(vocab_size=32000, special_tokens=ESPECIALES, show_progress=False,
                                     initial_alphabet=pre_tokenizers.ByteLevel.alphabet())
    muestra = textos_pares() + list(lineas_corpus(30_000_000))
    tok.train_from_iterator(muestra, entrenador)

    print("Convirtiendo el corpus en tokens...")
    total, lote = 0, []
    with open(ruta("corpus.bin"), "wb") as f:
        def volcar():
            ids = array("h")
            for e in tok.encode_batch(lote):
                ids.extend(e.ids)
                ids.append(0)
            ids.tofile(f)
            lote.clear()
            return len(ids)
        for linea in lineas_corpus():
            lote.append(linea)
            if len(lote) == 2000:
                total += volcar()
        if lote:
            total += volcar()
    perdidas_guardadas.clear()
    info = {"ancho": ancho, "capas": capas, "expertos": N, "activos": K, "contexto": ajustes["contexto"],
            "vocab": tok.get_vocab_size(), "pasos": 0, "corpus": total}
    modelo = construir()
    todos, activos = contar()
    print(f"Modelo: {todos:,} parámetros ({activos:,} activos por token)")
    print(f"Vocabulario {info['vocab']:,} tokens · corpus {total:,} tokens")


def contar():
    todos = sum(p.numel() for p in modelo.parameters())
    apagados = 0
    if info["expertos"]:
        uno = sum(p.numel() for p in modelo.bloques[0].ff.expertos[0].parameters())
        apagados = uno * (info["expertos"] - info["activos"]) * info["capas"]
    return todos, todos - apagados


def entrenar(pasos=2000):
    if modelo is None:
        return print("Primero: /crear 128 4")
    torch, disp = bibliotecas()
    T, B = info["contexto"], ajustes["lote"]
    # conversaciones: se repiten barajadas hasta llenar varias ventanas
    codigos = [e.ids + [0] for e in tok.encode_batch(textos_pares())]
    planos, inicios = [], []
    while len(planos) < max(20000, (T + 1) * 4):
        for c in random.sample(codigos, len(codigos)):
            inicios.append(len(planos))
            planos += c
    charla = torch.tensor(planos, dtype=torch.long)
    inicios = [i for i in inicios if i + T + 1 <= len(planos)]
    corpus = None
    p = ruta("corpus.bin")
    n = os.path.getsize(p) // 2 if os.path.exists(p) else 0
    if n > T + 1:
        corpus = torch.from_file(p, shared=False, size=n, dtype=torch.int16)
        if n * 0.05 > T + 2:
            n = int(n * 0.95)

    def lote():
        filas = []
        for _ in range(B):
            if corpus is None or random.random() < ajustes["mezcla"]:
                i, fuente = random.choice(inicios), charla
            else:
                i, fuente = random.randrange(n - T - 1), corpus
            filas.append(fuente[i:i + T + 1].long())
        x = torch.stack(filas).to(disp)
        return x[:, :-1], x[:, 1:]

    opt = torch.optim.AdamW(modelo.parameters(), lr=ajustes["lr"] or (6e-4 if info["ancho"] >= 256 else 1e-3))
    base = opt.param_groups[0]["lr"]
    escalador = torch.amp.GradScaler("cuda", enabled=disp == "cuda")
    modelo.train()
    print(f"Entrenando en {disp.upper()} (Ctrl+C para parar)")
    try:
        for i in range(1, pasos + 1):
            opt.param_groups[0]["lr"] = base * min(1, i / 100) * (0.55 + 0.45 * math.cos(math.pi * i / pasos))
            x, y = lote()
            with torch.autocast(disp, dtype=torch.float16, enabled=disp == "cuda"):
                salida = modelo(x)
                perdida = torch.nn.functional.cross_entropy(salida.flatten(0, 1).float(), y.flatten())
                extra = sum(b.ff.desequilibrio for b in modelo.bloques) if info["expertos"] else 0
            opt.zero_grad()
            escalador.scale(perdida + 0.01 * extra).backward()
            escalador.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
            escalador.step(opt)
            escalador.update()
            info["pasos"] += 1
            if i % 100 == 0 or i == pasos:
                v = perdida_validacion()
                perdidas_guardadas.append((info["pasos"], perdida.item(), v))
                if v is not None:
                    print(f"  validación {v:.4f}")
            if ajustes["autoguardar"] and i % ajustes["autoguardar"] == 0:
                guardar()
                modelo.train()
            if al_paso:
                al_paso(i, pasos, perdida.item())
                modelo.train()
            if i % 100 == 0 or i == pasos:
                print(f"  paso {i}/{pasos}   pérdida {perdida.item():.4f}")
    except KeyboardInterrupt:
        print("Parado. El modelo conserva lo aprendido.")
    except torch.cuda.OutOfMemoryError:
        print("Sin memoria en la GPU. Prueba /lote 4, /contexto 128 o un modelo más pequeño.")


def perdida_validacion(ventanas=8):
    """Pérdida con texto que el modelo no usa para entrenar."""
    p = os.path.join(carpeta, "corpus.bin")
    T = info["contexto"]
    n = os.path.getsize(p) // 2 if os.path.exists(p) else 0
    if n * 0.05 <= T + 2:
        return None
    torch, disp = bibliotecas()
    datos_ = torch.from_file(p, shared=False, size=n, dtype=torch.int16)
    ini = int(n * 0.95)
    g = random.Random(0)
    filas = torch.stack([datos_[i:i + T + 1].long() for i in (g.randrange(ini, n - T - 1) for _ in range(ventanas))]).to(disp)
    modelo.eval()
    with torch.no_grad():
        l = torch.nn.functional.cross_entropy(modelo(filas[:, :-1]).flatten(0, 1).float(), filas[:, 1:].flatten())
    modelo.train()
    return l.item()


def informacion():
    if modelo is None:
        return print("Todavía no hay modelo.")
    todos, activos = contar()
    print(f"Transformer: ancho {info['ancho']}, {info['capas']} capas, contexto {info['contexto']} tokens")
    print(f"{todos:,} parámetros ({activos:,} activos)  expertos {info['activos']}/{info['expertos']}")
    print(f"Tokenizador BPE de {info['vocab']:,} tokens · {info['pasos']} pasos · {bibliotecas()[1]}")


def ver_tokens(texto):
    if tok is None:
        return print("Primero crea un modelo (así se crea el tokenizador).")
    e = tok.encode(texto)
    print(f"{len(e.ids)} tokens:", " | ".join(tok.decode([i]) for i in e.ids))
    print("números:", e.ids)


def completar(texto, maximo=None, temperatura=None):
    torch, disp = bibliotecas()
    modelo.eval()
    ids = tok.encode(texto).ids
    nuevos = []
    temp = ajustes["temperatura"] if temperatura is None else temperatura
    with torch.no_grad():
        for _ in range(maximo or ajustes["longitud"]):
            x = torch.tensor([ids[-info["contexto"]:]], device=disp)
            l = modelo(x)[0, -1].float()
            for j in set(nuevos[-40:]):
                l[j] -= 0.15
            v, k = l.topk(min(ajustes["topk"], l.numel()))
            j = k[torch.multinomial((v / max(temp, 0.05)).softmax(-1), 1)].item()
            if j < 2:  # fin o turno del usuario
                break
            ids.append(j)
            nuevos.append(j)
    return tok.decode(nuevos)


def listo():
    return modelo is not None and info.get("pasos", 0) > 0


def responder(texto, maximo=None, temperatura=None):
    if not listo():
        return "(primero crea y entrena un modelo)"
    return completar(f"<|usuario|>{limpiar(texto)}<|claux|>", maximo, temperatura) or "..."


def guardar():
    with open(ruta("datos.txt"), "w", encoding="utf-8") as f:
        f.writelines(f"{q} | {r}\n" for q, r in datos)
    if modelo is not None:
        torch, _ = bibliotecas()
        tok.save(ruta("tokenizer.json"))
        with open(ruta("config.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, indent=2)
        with open(ruta("historial.csv"), "w") as f:
            f.write("paso,perdida,validacion\n")
            f.writelines(f"{p},{a:.5f},{'' if v is None else round(v, 5)}\n" for p, a, v in perdidas_guardadas)
        torch.save({"info": info, "pesos": modelo.state_dict(), "tok": tok.to_str(),
                    "datos": [list(p) for p in datos]}, ruta("modelo.pt"))
    print("Guardado en", os.path.abspath(carpeta))


def cargar():
    global modelo, info, tok
    torch, disp = bibliotecas()
    from tokenizers import Tokenizer
    d = torch.load(ruta("modelo.pt"), map_location=disp, weights_only=True)
    info, tok = d["info"], Tokenizer.from_str(d["tok"])
    datos[:] = [tuple(p) for p in d["datos"]]
    modelo = construir()
    modelo.load_state_dict(d["pesos"])
    print("Modelo cargado")


def examen():
    if not listo():
        return print("Primero entrena un modelo.")
    muestra = random.sample(datos, min(50, len(datos)))
    ok = sum(responder(q, 60, 0.05) == r for q, r in muestra)
    print(f"Examen: {ok} de {len(muestra)} exactas")


def prueba():
    """Batería completa; deja el informe en prueba.txt"""
    if not listo():
        return print("Primero entrena un modelo.")
    torch, disp = bibliotecas()
    informe = []

    def di(t):
        informe.append(t)
        print(t)

    di("=== PRUEBA DE TU IA ===")
    todos, activos = contar()
    di(f"{todos:,} parámetros, {activos:,} activos, {info['pasos']} pasos, {disp}")
    muestra = random.sample(datos, min(30, len(datos)))
    ok = sum(responder(q, 60, 0.05) == r for q, r in muestra)
    di(f"1. Memoria (preguntas de tus datos): {ok}/{len(muestra)}")
    ok = 0
    for _ in range(15):
        a, b = random.randint(0, 99), random.randint(1, 9)
        ok += str(a + b) in responder(f"cuanto es {a} mas {b}", 30, 0.05).split()
    di(f"2. Sumas al azar: {ok}/15")
    ok = sum(c in responder(f"capital de {p}", 30, 0.05) for p, c in CAPITALES.items())
    di(f"3. Capitales: {ok}/{len(CAPITALES)}")
    di("4. Preguntas abiertas (júzgalas tú):")
    for q in ["hola", "que es una ia", "que te gusta", "cuentame una historia", "como te sientes"]:
        di(f"   {q} -> {responder(q, 60)}")
    di("5. Texto largo:")
    for inicio in ["Una mañana,", "El libro", "Cuando llegamos"]:
        t = completar(inicio, ajustes["longitud"])
        palabras = t.split()
        variedad = 100 * len(set(palabras)) // max(1, len(palabras))
        di(f"   [{len(palabras)} palabras, {variedad}% distintas] {inicio}{t}")
    t0 = time.time()
    n = len(tok.encode(completar("La", 100)).ids)
    di(f"6. Velocidad: {n / max(0.001, time.time() - t0):.0f} tokens/s")
    with open(ruta("prueba.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(informe))
    print("Informe en", ruta("prueba.txt"))


# ---------- IA ayudante ----------
PERMITIDAS = ("/generar", "/libros", "/web", "/crear", "/contexto", "/lote", "/mezcla", "/entrenar", "/probar",
              "/escribir", "/prueba", "/examen", "/guardar", "/cargar", "/longitud", "/temperatura", "/datos", "/gpu",
              "/info", "/tokens", "/cpu", "/lr", "/topk", "/autoguardar", "/validar")
INSTRUCCIONES = """Controlas un laboratorio que crea y entrena un modelo de lenguaje propio. Responde SOLO con JSON:
{"respuesta":"texto breve en español","acciones":[...]}
Acciones: {"tipo":"datos","lineas":["pregunta | respuesta"]} o {"tipo":"orden","orden":"/..."}.
Órdenes: /generar N (textos al corpus), /libros N, /web MB, /contexto N, /crear ANCHO CAPAS [EXPERTOS ACTIVOS],
/lote N, /mezcla 0a1, /entrenar PASOS, /probar pregunta, /escribir inicio, /prueba, /examen, /longitud N,
/temperatura X, /cpu si|no, /lr X, /topk N, /autoguardar N, /info, /tokens texto, /validar, /guardar, /cargar, /datos, /gpu. Después de cambiar datos o corpus hay que usar /crear otra vez
(borra lo aprendido). /crear usa un modelo nuevo."""


def pedir(camino, cuerpo=None):
    cab = {"Content-Type": "application/json", "User-Agent": "laboratorio-claux"}
    if api["clave"]:
        cab["Authorization"] = "Bearer " + api["clave"]
    pet = urllib.request.Request(api["url"] + camino, json.dumps(cuerpo).encode() if cuerpo else None, cab)
    try:
        with urllib.request.urlopen(pet, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        pista = {401: "clave incorrecta", 403: "revisa la clave", 404: "ese modelo no existe, mira /modelos",
                 429: "demasiadas peticiones, espera"}.get(e.code, "")
        raise RuntimeError(f"la IA respondió {e.code} {pista}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"no pude conectar con {api['url']} ({e.reason})")


def asistente(texto):
    if not api["modelo"]:
        return print("Falta el nombre del modelo ayudante (Ver modelos).")
    historial.append({"role": "user", "content": texto})
    estado = (f"\nEstado: {len(datos)} conversaciones, corpus {tamano_corpus():.1f} MB, "
              f"modelo {json.dumps(info) if modelo else 'sin crear'}.")
    r = pedir("/chat/completions", {"model": api["modelo"], "max_tokens": 4000,
              "messages": [{"role": "system", "content": INSTRUCCIONES + estado}] + historial[-8:]})
    t = r["choices"][0]["message"]["content"] or ""
    historial.append({"role": "assistant", "content": t})
    try:
        j = json.loads(t[t.index("{"):t.rindex("}") + 1])
    except ValueError:
        return print("IA:", t)
    print("IA:", j.get("respuesta", ""))
    for a in j.get("acciones", [])[:12]:
        if a.get("tipo") == "datos":
            print(f"Añadidas {anadir(a.get('lineas', []))} conversaciones")
        elif a.get("tipo") == "orden":
            o = str(a.get("orden", "")).strip()
            if o.split(" ")[0] in PERMITIDAS:
                print("IA ejecuta:", o)
                orden(o)
            else:
                print("Orden no permitida para la IA:", o)


AYUDA = """ /generar 1000000   /libros 20   /web 500 (MB)   /datos   /abrir archivo.txt
 /crear ANCHO CAPAS [EXPERTOS ACTIVOS]   /contexto 256   /lote 16   /mezcla 0.3
 /entrenar 5000   /probar hola   /escribir Erase una vez   /longitud 1000   /temperatura 0.7
 /info   /tokens un texto   /validar   /cpu si|no   /lr 0.0005   /topk 40   /autoguardar 500
 /prueba   /examen   /guardar   /cargar   /gpu   /conectar nvidia|ollama   /modelos   /modelo NOMBRE   /salir"""


def orden(linea):
    o, _, x = linea.strip().partition(" ")
    x = x.strip()
    if o == "/ayuda":
        print(AYUDA)
    elif o == "/generar":
        generar_datos(int(x or 1000))
    elif o == "/libros":
        libros(int(x or 10))
    elif o == "/web":
        web(float(x or 100))
    elif o == "/datos":
        print(f"{len(datos)} conversaciones, corpus {tamano_corpus():.1f} MB en {os.path.abspath(carpeta)}")
    elif o == "/abrir":
        with open(x.strip('"'), encoding="utf-8-sig", errors="replace") as f:
            lineas = f.read().splitlines()
        if any("|" in l for l in lineas[:20]):
            print(f"Añadidas {anadir(lineas)} conversaciones")
        else:
            with open(ruta("corpus.txt"), "a", encoding="utf-8") as f:
                f.writelines(l + "\n" for l in lineas if l.strip())
            print(f"Texto añadido. Corpus: {tamano_corpus():.1f} MB")
    elif o == "/crear":
        crear(x or "128 4")
    elif o in ("/contexto", "/lote", "/longitud"):
        ajustes[o[1:]] = max(1 if o == "/lote" else 16, min(int(x), 20000))
        print(o[1:], "=", ajustes[o[1:]], "(contexto se aplica al crear)" if o == "/contexto" else "")
    elif o in ("/temperatura", "/mezcla"):
        ajustes[o[1:]] = float(x.replace(",", "."))
        print(o[1:], "=", ajustes[o[1:]])
    elif o == "/info":
        informacion()
    elif o == "/tokens":
        ver_tokens(x or "hola, como estas?")
    elif o == "/validar":
        v = perdida_validacion() if modelo is not None else None
        print("Necesitas un modelo y más corpus." if v is None else f"Validación: {v:.4f}")
    elif o == "/cpu":
        modo_cpu(x.lower() not in ("no", "off", "0"))
    elif o == "/lr":
        ajustes["lr"] = max(0.0, float(x.replace(",", ".")))
        print("lr =", ajustes["lr"] or "automático")
    elif o in ("/topk", "/autoguardar"):
        ajustes[o[1:]] = max(1 if o == "/topk" else 0, int(x))
        print(o[1:], "=", ajustes[o[1:]])
    elif o == "/entrenar":
        entrenar(int(x or 2000))
    elif o == "/probar":
        print("Claux:", responder(x))
    elif o == "/escribir":
        print(x + completar(x or "Una mañana,") if listo() else "Primero entrena un modelo.")
    elif o == "/prueba":
        prueba()
    elif o == "/examen":
        examen()
    elif o == "/guardar":
        guardar()
    elif o == "/cargar":
        cargar()
    elif o == "/gpu":
        torch, disp = bibliotecas()
        print(torch.cuda.get_device_name(0) if disp == "cuda" else "PyTorch no detecta GPU NVIDIA: usa la CPU")
    elif o == "/conectar":
        api["url"] = {"nvidia": NVIDIA, "ollama": OLLAMA}.get(x or "nvidia", x.rstrip("/"))
        api["clave"] = "" if api["url"] == OLLAMA else (getpass.getpass("Clave: ").strip() or api["clave"])
    elif o == "/modelos":
        for m in sorted(d["id"] for d in pedir("/models")["data"]):
            if x.lower() in m.lower():
                print(" ", m)
    elif o == "/modelo":
        api["modelo"] = x
        print("Modelo ayudante:", x)
    else:
        print("No conozco esa orden. Escribe /ayuda")


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(errors="replace")
    print("=== LABORATORIO CLAUX ===", AYUDA, sep="\n")
    while True:
        try:
            linea = input("\nlab> ").strip()
            if linea == "/salir":
                break
            if linea.startswith("/"):
                orden(linea)
            elif linea:
                asistente(linea)
        except (EOFError, KeyboardInterrupt):
            break
        except Exception as e:
            print("Error:", e)


if __name__ == "__main__":
    main()
