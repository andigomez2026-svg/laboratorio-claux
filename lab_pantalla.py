#!/usr/bin/env python3
"""Laboratorio Claux en la terminal.   python lab_pantalla.py
Necesita lab_terminal.py en la misma carpeta."""
import os, shutil, sys, textwrap, threading, time
import lab_terminal as L

CAMPOS = {"clave": "API KEY", "modelo_ia": "MODELO DE LA IA AYUDANTE", "carpeta": "CARPETA DE TU IA",
          "ancho": "ANCHO", "capas": "CAPAS", "expertos": "EXPERTOS", "activos": "ACTIVOS",
          "cantidad": "TEXTOS", "pasos": "PASOS",
          "chat": "CHAT CON LA AYUDANTE", "mio": "CHAT CON MI IA"}
GIRO = "|/-\\"
BOTONES = ["Elegir carpeta", "Conectar NVIDIA", "Ollama", "Ver modelos", "Generar", "Libros",
           "Crear", "Entrenar", "Prueba", "Info", "Validar", "Modo CPU", "Guardar", "Cargar", "Salir"]


def color(texto, codigo):
    return f"\x1b[{codigo}m{texto}\x1b[0m"


CIAN, ROSA, VERDE, GRIS, AMARILLO = "38;5;51", "38;5;213", "38;5;84", "38;5;244", "38;5;221"


class Pantalla:
    def __init__(self):
        self.valor = {"clave": L.api["clave"], "modelo_ia": "", "carpeta": os.path.join(os.getcwd(), "mi_ia"),
                      "ancho": "128", "capas": "4", "expertos": "0", "activos": "0", "cantidad": "100000",
                      "pasos": "3000", "chat": "", "mio": ""}
        self.orden = list(CAMPOS)[:9] + BOTONES + ["chat", "mio"]
        self.foco = 0
        self.lineas = ["Tab o flechas: moverte. Enter: pulsar o enviar. Esc: salir."]
        self.mias = ["Crea y entrena tu IA, y háblale aquí."]
        self.vivo = ["Aquí verás los datos y el entrenamiento en directo."]
        self.perdidas = []
        self.avance = (0, 1)
        self.parcial = ""
        self.real = sys.stdout
        self.sigue = True
        self.ultimo = 0
        self.ocupado = ""          # qué está haciendo ahora
        self.vuelta = 0
        self.desde = 0
        self.candado = threading.RLock()

    # lo que imprime el laboratorio cae en el cuadro de la ayudante
    def write(self, t):
        self.parcial += t
        while "\n" in self.parcial:
            linea, self.parcial = self.parcial.split("\n", 1)
            self.lineas = (self.lineas + [linea])[-300:]
            self.dibujar()

    def flush(self):
        pass

    def activo(self, x):
        return self.orden[self.foco] == x

    def caja(self, titulo, textos, ancho, tono):
        cab = ("─ " + titulo + " ")[:ancho - 2]
        medio = [color("│ ", tono) + t[:ancho - 4].ljust(ancho - 4) + color(" │", tono) for t in textos]
        return [color("┌" + cab + "─" * (ancho - 2 - len(cab)) + "┐", tono), *medio,
                color("└" + "─" * (ancho - 2) + "┘", tono)]

    def campo(self, c, ancho):
        texto = "*" * len(self.valor[c]) if c == "clave" else self.valor[c]
        texto = (texto + ("█" if self.activo(c) else ""))[-(ancho - 4):]
        return self.caja(CAMPOS[c], [texto], ancho, CIAN if self.activo(c) else GRIS)

    @staticmethod
    def juntas(*cajas):
        return ["".join(f) for f in zip(*cajas)]

    def ajustar_texto(self, lineas, ancho, alto):
        r = []
        for l in lineas:
            r += textwrap.wrap(l, ancho) or [""]
        r = r[-alto:]
        return r + [""] * (alto - len(r))

    def grafica(self, ancho):
        """Barras de la pérdida, de 3 filas: cuanto más bajas, mejor."""
        v = self.perdidas
        if len(v) > ancho:
            v = [v[i * len(v) // ancho] for i in range(ancho)]
        tope = max(v, default=0) or 1
        alturas = [max(1, round(x / tope * 6)) for x in v]
        return ["".join("█" if a >= n + 2 else "▄" if a == n + 1 else " " for a in alturas) for n in (4, 2, 0)]

    def marco(self):
        cols, filas = shutil.get_terminal_size((100, 35))
        W = max(76, cols - 1)
        titulo = "  ◆ LABORATORIO CLAUX"
        if L.modelo is not None:
            todos, activos = L.contar()
            titulo += f"   {todos / 1e6:.1f}M parámetros · {activos / 1e6:.1f}M activos · {L.info['pasos']} pasos"
        titulo = titulo[:W].ljust(W)
        estado = f"  {GIRO[self.vuelta % 4]} TRABAJANDO" if self.ocupado else "  ● LISTO"
        titulo = (titulo.rstrip() + estado + ("  [CPU]" if L.ajustes["cpu"] else ""))[:W].ljust(W)
        tonos = (54, 55, 56, 57, 63, 69)  # degradado
        trozo = W // len(tonos) + 1
        salida = ["".join(color(titulo[i * trozo:(i + 1) * trozo], f"1;97;48;5;{t}") for i, t in enumerate(tonos))]
        salida += self.juntas(self.campo("clave", W // 2), self.campo("modelo_ia", W - W // 2))
        salida += self.campo("carpeta", W)
        salida += self.juntas(*[self.campo(c, W // 6) for c in ("ancho", "capas", "expertos", "activos", "cantidad", "pasos")])
        fila, largo = "", 0
        for b in BOTONES:
            n = len(b) + 2
            if largo + n + 1 > W:
                salida.append(fila)
                fila, largo = "", 0
            fila += color(f" {b} ", "1;30;48;5;51" if self.activo(b) else "97;48;5;238") + " "
            largo += n + 1
        salida.append(fila)
        i, total = self.avance
        hueco = W - 32
        lleno = hueco * i // total
        ultima = f"{self.perdidas[-1]:.4f}" if self.perdidas else "-"
        barra = f"{'█' * lleno}{'░' * (hueco - lleno)} {100 * i // total:3d}% pérdida {ultima}"
        vivo = [barra, *self.grafica(W - 4), *self.ajustar_texto(self.vivo, W - 4, 3)]
        salida += self.caja("EN VIVO", vivo, W, VERDE)
        alto = max(3, filas - len(salida) - 6)
        a = W // 2
        salida += self.juntas(
            self.caja(self.rueda("AYUDANTE"), self.ajustar_texto(self.lineas, a - 4, alto), a, AMARILLO),
            self.caja(self.rueda("MI IA"), self.ajustar_texto(self.mias, W - a - 4, alto), W - a, ROSA))
        salida += self.juntas(self.campo("chat", a), self.campo("mio", W - a))
        return salida

    def dibujar(self):
        with self.candado:
            try:
                marco = self.marco()
            except Exception:
                return  # el motor está cambiando de modelo; se dibuja en la siguiente vuelta
            self.real.write("\x1b[H" + "\n".join(l + "\x1b[K" for l in marco) + "\x1b[J")
            self.real.flush()

    def trabajar(self, que, funcion):
        """Ejecuta algo mientras gira la ruedita."""
        fin = threading.Event()
        self.ocupado, self.desde = que, time.time()

        def girar():
            while not fin.wait(0.12):
                self.vuelta += 1
                self.dibujar()

        hilo = threading.Thread(target=girar, daemon=True)
        hilo.start()
        try:
            funcion()
        finally:
            fin.set()
            hilo.join()
            self.ocupado = ""

    def rueda(self, quien):
        if not self.ocupado or quien not in ("AYUDANTE", "MI IA"):
            return quien
        if (quien == "MI IA") != (self.ocupado == "tu IA escribe"):
            return quien
        return f"{quien} {GIRO[self.vuelta % 4]} {self.ocupado} {int(time.time() - self.desde)}s"

    def en_vivo(self, i, total, perdida):
        """La llama el entrenamiento en cada paso."""
        self.avance = (i, total)
        if i == 1 or i % max(1, total // 200) == 0:
            self.perdidas.append(perdida)
        if L.datos and (i == 1 or i % max(1, total // 20) == 0):
            q = L.datos[0][0]
            self.vivo.append(f"paso {i}: a «{q}» tu IA dice «{L.responder(q, 30)}»")
        if time.time() - self.ultimo > 0.15 or i == total:
            self.ultimo = time.time()
            self.dibujar()

    def generando(self, i, total, texto):
        """La llaman el generador y la descarga de texto."""
        self.avance = (i, total)
        self.vivo = (self.vivo + [" ".join(texto.split())[:200]])[-3:]
        self.dibujar()

    def preparar(self):
        """Pasa al motor lo que hay escrito en los cuadros."""
        L.carpeta = self.valor["carpeta"].strip().strip('"') or "mi_ia"
        L.api["clave"] = self.valor["clave"].strip()
        L.api["modelo"] = self.valor["modelo_ia"].strip()
        L.al_paso, L.al_generar = self.en_vivo, self.generando

    def elegir_carpeta(self):
        try:
            import tkinter
            from tkinter import filedialog
            raiz = tkinter.Tk()
            raiz.withdraw()
            raiz.attributes("-topmost", True)
            elegida = filedialog.askdirectory(title="¿Dónde guardo tu IA?")
            raiz.destroy()
        except Exception:
            return print("No pude abrir la ventana. Escribe la ruta en CARPETA DE TU IA.")
        if elegida:
            self.valor["carpeta"] = os.path.normpath(elegida)
            print("Tu IA se guardará en", self.valor["carpeta"])

    def limpiar_vivo(self):
        self.perdidas, self.vivo, self.avance = [], [], (0, 1)

    def pulsar(self, b):
        v = self.valor
        self.preparar()
        if b == "Salir":
            self.sigue = False
        elif b == "Elegir carpeta":
            self.elegir_carpeta()
        elif b == "Conectar NVIDIA":
            L.api["url"] = L.NVIDIA
            print("NVIDIA elegido. Pon tu API KEY, pulsa Ver modelos y escribe el nombre.")
        elif b == "Ollama":
            L.api["url"] = L.OLLAMA
            v["clave"] = L.api["clave"] = ""
            print("Ollama elegido (en tu PC).")
        elif b == "Ver modelos":
            L.orden("/modelos " + v["modelo_ia"])
        elif b == "Generar":
            self.limpiar_vivo()
            L.generar_datos(int(v["cantidad"]))
        elif b == "Libros":
            self.limpiar_vivo()
            L.libros(20)
        elif b == "Crear":
            L.crear(f"{v['ancho']} {v['capas']} {v['expertos']} {v['activos']}")
        elif b == "Entrenar":
            self.limpiar_vivo()
            L.entrenar(int(v["pasos"]))
            if L.listo():
                L.guardar()
        elif b == "Info":
            L.informacion()
        elif b == "Validar":
            L.orden("/validar")
        elif b == "Modo CPU":
            L.modo_cpu(not L.ajustes["cpu"])
        elif b == "Prueba":
            L.prueba()
        elif b == "Guardar":
            L.guardar()
        elif b == "Cargar":
            L.cargar()

    def enviar(self, campo):
        t = self.valor[campo].strip()
        self.valor[campo] = ""
        if not t:
            return
        self.preparar()
        if campo == "mio" and not t.startswith("/"):
            self.mias += ["Tú: " + t]
            self.trabajar("tu IA escribe", lambda: self.mias.append("IA: " + L.responder(t)))
            return
        print("Tú:", t)
        if t == "/salir":
            self.sigue = False
        elif t.startswith("/"):
            if t.startswith(("/entrenar", "/generar", "/web", "/libros")):
                self.limpiar_vivo()
            self.trabajar("ejecutando", lambda: L.orden(t))
        else:
            self.trabajar("pensando", lambda: L.asistente(t))

    def tecla(self, k):
        campo = self.orden[self.foco]
        es_caja = campo in self.valor
        if k == "ESC":
            self.sigue = False
        elif k in ("\t", "ABAJO") or (k == "DER" and not es_caja):
            self.foco = (self.foco + 1) % len(self.orden)
        elif k in ("ATRAS", "ARRIBA") or (k == "IZQ" and not es_caja):
            self.foco = (self.foco - 1) % len(self.orden)
        elif k in ("\r", "\n"):
            try:
                if campo in ("chat", "mio"):
                    self.enviar(campo)
                elif es_caja:
                    self.foco += 1
                else:
                    if campo in ("Salir", "Elegir carpeta"):
                        self.pulsar(campo)
                    else:
                        self.trabajar(campo.lower(), lambda: self.pulsar(campo))
            except KeyboardInterrupt:
                print("Parado.")
            except Exception as e:
                print("Error:", e)
        elif es_caja and k in ("\x08", "\x7f"):
            self.valor[campo] = self.valor[campo][:-1]
        elif es_caja and len(k) == 1 and k.isprintable():
            self.valor[campo] += k


def leer_tecla():
    if os.name == "nt":
        import msvcrt
        k = msvcrt.getwch()
        if k in ("\x00", "\xe0"):
            return {"H": "ARRIBA", "P": "ABAJO", "K": "IZQ", "M": "DER", "\x0f": "ATRAS"}.get(msvcrt.getwch(), "")
    else:
        k = os.read(0, 1)
        while True:  # completa letras con tilde
            try:
                k = k.decode()
                break
            except UnicodeDecodeError:
                k += os.read(0, 1)
        if k == "\x1b":
            import select
            if not select.select([0], [], [], 0.05)[0]:
                return "ESC"
            return {b"[A": "ARRIBA", b"[B": "ABAJO", b"[C": "DER", b"[D": "IZQ", b"[Z": "ATRAS"}.get(os.read(0, 2), "")
    return "ESC" if k == "\x1b" else k


def main():
    os.system("")  # activa los colores y el control del cursor en Windows
    p = Pantalla()
    if os.name != "nt":
        import termios, tty
        antes = termios.tcgetattr(0)
        tty.setcbreak(0)
    sys.stdout = p
    p.real.write("\x1b[?1049h\x1b[?25l")
    try:
        while p.sigue:
            p.dibujar()
            try:
                p.tecla(leer_tecla())
            except KeyboardInterrupt:
                break
    finally:
        p.real.write("\x1b[?25h\x1b[?1049l")
        sys.stdout = p.real
        if os.name != "nt":
            termios.tcsetattr(0, termios.TCSADRAIN, antes)


if __name__ == "__main__":
    main()
