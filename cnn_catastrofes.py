
import os
import random
import tkinter as tk
from tkinter import filedialog

import cv2
import numpy as np

from PIL import Image, ImageTk

from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix, classification_report

from tensorflow.keras.models import Sequential, load_model
from tensorflow.keras.layers import (
    Input,
    Conv2D,
    LeakyReLU,
    MaxPooling2D,
    Dropout,
    GlobalAveragePooling2D,
    Dense
)
from tensorflow.keras.utils import Sequence, to_categorical
from tensorflow.keras.optimizers import SGD
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau

import threading

# 1. CONFIGURACION
DATASET_DIR = r"C:\Users\lalov\OneDrive\Documentos\Semestre 9\IA\Catastrofes\img256"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_PATH = os.path.join(BASE_DIR, "modelo_catastrofes_v3.keras")

IMG_H = 256
IMG_W = 256
IMG_C = 3

CATEGORIAS = [
    "incendio",
    "terremoto",
    "tornado",
    "inundacion"
]

MAX_IMAGENES = 2000

BATCH_SIZE = 8
EPOCHS = 10

# Analizar 1 de cada N fotogramas
FRAME_SKIP = 3
REENTRENAR = False

random.seed(42)
np.random.seed(42)

# 2. PREPROCESAMIENTO DE IMAGENES
def preparar_imagen(imagen):

    imagen = imagen.convert("RGB")

    imagen.thumbnail(
        (IMG_W, IMG_H),
        Image.Resampling.LANCZOS
    )

    fondo = Image.new(
        "RGB",
        (IMG_W, IMG_H),
        (0, 0, 0)
    )

    x = (IMG_W - imagen.width) // 2
    y = (IMG_H - imagen.height) // 2
    fondo.paste(imagen, (x, y))

    arreglo = np.array(
        fondo,
        dtype=np.float32
    )

    arreglo = arreglo / 255.0

    return arreglo

# 3. GENERADOR DE IMAGENES POR LOTES
class GeneradorImagenes(Sequence):

    def __init__(
        self,
        rutas,
        etiquetas,
        batch_size=BATCH_SIZE,
        shuffle=False,
        **kwargs
    ):

        super().__init__(**kwargs)

        self.rutas = rutas
        self.etiquetas = etiquetas
        self.batch_size = batch_size
        self.shuffle = shuffle

        self.indices = np.arange(len(self.rutas))

        self.on_epoch_end()

    def __len__(self):

        return int(
            np.ceil(len(self.rutas) / self.batch_size)
        )

    def __getitem__(self, indice):

        inicio = indice * self.batch_size

        fin = min(
            inicio + self.batch_size,
            len(self.rutas)
        )

        indices_lote = self.indices[inicio:fin]

        X_lote = np.empty(
            (len(indices_lote), IMG_H, IMG_W, IMG_C),
            dtype=np.float32
        )

        y_lote = self.etiquetas[indices_lote]

        for posicion, indice_imagen in enumerate(indices_lote):

            ruta = self.rutas[indice_imagen]

            with Image.open(ruta) as imagen:

                X_lote[posicion] = preparar_imagen(imagen)

        Y_lote = to_categorical(
            y_lote,
            num_classes=len(CATEGORIAS)
        )

        return X_lote, Y_lote

    def on_epoch_end(self):

        if self.shuffle:
            np.random.shuffle(self.indices)

 # 4. OBTENER RUTAS Y ETIQUETAS
def cargar_rutas_dataset():

    rutas = []
    etiquetas = []

    extensiones = (
        ".jpg",
        ".jpeg",
        ".png",
        ".bmp",
        ".tiff",
        ".tif"
    )

    for indice, categoria in enumerate(CATEGORIAS):

        ruta_categoria = os.path.join(
            DATASET_DIR,
            categoria
        )

        if not os.path.isdir(ruta_categoria):
            raise FileNotFoundError(
                f"No existe la carpeta: {ruta_categoria}"
            )

        archivos = [
            archivo
            for archivo in os.listdir(ruta_categoria)
            if archivo.lower().endswith(extensiones)
        ]

        if not archivos:
            raise ValueError(
                f"No hay imágenes en la categoría: {categoria}"
            )

        seleccion = random.sample(
            archivos,
            min(MAX_IMAGENES, len(archivos))
        )

        print(
            f"\n{categoria}: {len(seleccion)} imágenes"
        )

        for archivo in seleccion:

            ruta = os.path.join(
                ruta_categoria,
                archivo
            )

            rutas.append(ruta)
            etiquetas.append(indice)

    return (
        np.array(rutas, dtype=object),
        np.array(etiquetas, dtype=np.int32)
    )

 # 5. CONSTRUCCION DE LA NUEVA CNN 
def construir_modelo():

    modelo = Sequential()

    modelo.add(
        Input(shape=(IMG_H, IMG_W, IMG_C))
    )

    # BLOQUE 1: 32 FILTROS

    modelo.add(
        Conv2D(
            32,
            (3, 3),
            padding="same"
        )
    )

    modelo.add(
        LeakyReLU(negative_slope=0.1)
    )

    modelo.add(
        MaxPooling2D(pool_size=(2, 2))
    )

    modelo.add(
        Dropout(0.20)
    )

    # BLOQUE 2: 64 FILTROS

    modelo.add(
        Conv2D(
            64,
            (3, 3),
            padding="same"
        )
    )

    modelo.add(
        LeakyReLU(negative_slope=0.1)
    )

    modelo.add(
        MaxPooling2D(pool_size=(2, 2))
    )

    modelo.add(
        Dropout(0.25)
    )

    # BLOQUE 3: 128 FILTROS

    modelo.add(
        Conv2D(
            128,
            (3, 3),
            padding="same"
        )
    )

    modelo.add(
        LeakyReLU(negative_slope=0.1)
    )

    modelo.add(
        MaxPooling2D(pool_size=(2, 2))
    )

    modelo.add(
        Dropout(0.30)
    )

    # REDUCCION DE CARACTERISTICAS

    modelo.add(
        GlobalAveragePooling2D()
    )

    # CAPA DENSA

    modelo.add(
        Dense(128)
    )

    modelo.add(
        LeakyReLU(negative_slope=0.1)
    )

    modelo.add(
        Dropout(0.5)
    )

    # CAPA DE CLASIFICACION

    modelo.add(
        Dense(
            len(CATEGORIAS),
            activation="softmax"
        )
    )

    modelo.compile(
        optimizer=SGD(
            learning_rate=0.01,
            momentum=0.9
        ),
        loss="categorical_crossentropy",
        metrics=["accuracy"]
    )

    return modelo

 # 6. ENTRENAMIENTO Y EVALUACION
def entrenar_modelo():

    print("\nPreparando dataset...")

    rutas, etiquetas = cargar_rutas_dataset()

    train_rutas, test_rutas, train_y, test_y = train_test_split(
        rutas,
        etiquetas,
        test_size=0.20,
        random_state=42,
        stratify=etiquetas
    )

    train_rutas, valid_rutas, train_y, valid_y = train_test_split(
        train_rutas,
        train_y,
        test_size=0.20,
        random_state=13,
        stratify=train_y
    )

    print("\nDistribución del dataset:")
    print("Entrenamiento:", len(train_rutas))
    print("Validación:", len(valid_rutas))
    print("Prueba:", len(test_rutas))

    train_gen = GeneradorImagenes(
        train_rutas,
        train_y,
        shuffle=True
    )

    valid_gen = GeneradorImagenes(
        valid_rutas,
        valid_y
    )

    test_gen = GeneradorImagenes(
        test_rutas,
        test_y
    )

    modelo = construir_modelo()

    print("\nArquitectura de la nueva CNN:")
    modelo.summary()

    parada = EarlyStopping(
        monitor="val_loss",
        patience=5,
        restore_best_weights=True
    )

    reducir_lr = ReduceLROnPlateau(
        monitor="val_loss",
        factor=0.5,
        patience=2,
        min_lr=0.00001,
        verbose=1
    )

    print("\nComenzando entrenamiento...\n")

    modelo.fit(
        train_gen,
        validation_data=valid_gen,
        epochs=EPOCHS,
        callbacks=[parada, reducir_lr],
        verbose=1
    )

    # EVALUACION GENERAL

    print("\nEvaluando con datos de prueba...")

    perdida, precision = modelo.evaluate(
        test_gen,
        verbose=1
    )

    print("\nResultados finales:")
    print("Pérdida:", perdida)
    print("Precisión:", precision)

    # PREDICCIONES PARA LA MATRIZ DE CONFUSION

    print("\nGenerando matriz de confusión...")

    predicciones = modelo.predict(
        test_gen,
        verbose=1
    )

    predicciones_clase = np.argmax(
        predicciones,
        axis=1
    )

    # MATRIZ DE CONFUSION

    matriz = confusion_matrix(
        test_y,
        predicciones_clase,
        labels=np.arange(len(CATEGORIAS))
    )

    print("\nMATRIZ DE CONFUSION")
    print("Filas = categoría real")
    print("Columnas = categoría predicha")

    print("\nCategorías:", CATEGORIAS)
    print(matriz)

    # REPORTE POR CATEGORIA

    print("\nREPORTE DE CLASIFICACION")

    print(
        classification_report(
            test_y,
            predicciones_clase,
            labels=np.arange(len(CATEGORIAS)),
            target_names=CATEGORIAS,
            zero_division=0
        )
    )

    # GUARDAR MODELO

    modelo.save(MODEL_PATH)

    print("\nModelo guardado correctamente en:")
    print(MODEL_PATH)

    return modelo

 # 7. ENTRENAR MODELO
def obtener_modelo():

    if os.path.exists(MODEL_PATH) and not REENTRENAR:

        print("\nCargando modelo de la versión 2...")

        modelo = load_model(MODEL_PATH)

        print("Modelo cargado correctamente.")

        return modelo

    return entrenar_modelo()


 # 8. SELECCIONAR VIDEO
 
def seleccionar_video():

    ventana = tk.Tk()

    ventana.withdraw()
    ventana.update()

    ruta_video = filedialog.askopenfilename(
        parent=ventana,
        title="Selecciona el video que deseas analizar",
        filetypes=[
            ("Videos", "*.mp4 *.avi *.mov *.mkv *.wmv"),
            ("Todos los archivos", "*.*")
        ]
    )
    if not ruta_video:
        ventana.destroy()
        return None, None
    return ventana, ruta_video

 # 9. REPRODUCCION Y ANALISIS DEL VIDEO
def analizar_video(modelo, ventana, ruta_video):

    captura = cv2.VideoCapture(ruta_video)

    if not captura.isOpened():

        print("No se pudo abrir el video.")

        captura.release()
        ventana.destroy()

        return

    ventana.deiconify()

    ventana.title("Detector de Catástrofes Naturales")
    ventana.geometry("1000x700")

    titulo = tk.Label(
        ventana,
        text="ANÁLISIS DE CATÁSTROFES NATURALES",
        font=("Arial", 18, "bold")
    )
    titulo.pack(pady=10)

    panel_video = tk.Label(ventana)
    panel_video.pack(pady=10)

    resultado = tk.Label(
        ventana,
        text="Analizando video...",
        font=("Arial", 16, "bold"),
        fg="blue"
    )
    resultado.pack(pady=15)

    probabilidades_label = tk.Label(
        ventana,
        text="",
        font=("Arial", 11)
    )
    probabilidades_label.pack(pady=5)

    estado = tk.Label(
        ventana,
        text="Reproduciendo video",
        font=("Arial", 10)
    )
    estado.pack(pady=5)

    fps = captura.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        fps = 30

    intervalo = max(1, int(1000 / fps))

    contador_frames = 0

    # VARIABLES COMPARTIDAS ENTRE HILOS

    bloqueo = threading.Lock()

    datos = {
        "prediccion": None,
        "ocupado": False,
        "error": None
    }

    video_cerrado = False

    def cerrar():

        nonlocal video_cerrado

        video_cerrado = True

        captura.release()
        ventana.destroy()

    ventana.protocol(
        "WM_DELETE_WINDOW",
        cerrar
    )

     # PREDICCION EN SEGUNDO PLANO
    def ejecutar_prediccion(frame):

        try:

            imagen_pil = Image.fromarray(frame)

            imagen_preparada = preparar_imagen(
                imagen_pil
            )

            entrada = np.expand_dims(
                imagen_preparada,
                axis=0
            )

            predicciones = modelo(
                entrada,
                training=False
            ).numpy()[0]

            with bloqueo:

                datos["prediccion"] = predicciones
                datos["error"] = None

        except Exception as error:

            with bloqueo:
                datos["error"] = str(error)

        finally:

            with bloqueo:
                datos["ocupado"] = False

     # REPRODUCCION DEL VIDEO
    def reproducir():

        nonlocal contador_frames

        if video_cerrado or not ventana.winfo_exists():
            return

        correcto, frame = captura.read()

        if not correcto:

            resultado.config(
                text="Video finalizado",
                fg="black"
            )

            estado.config(
                text="Análisis terminado"
            )

            captura.release()

            return

        contador_frames += 1

        frame_rgb = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        # SOLICITAR PREDICCION SIN DETENER EL VIDEO

        if contador_frames % FRAME_SKIP == 1:

            iniciar_prediccion = False

            with bloqueo:

                if not datos["ocupado"]:

                    datos["ocupado"] = True
                    iniciar_prediccion = True

            if iniciar_prediccion:

                hilo = threading.Thread(
                    target=ejecutar_prediccion,
                    args=(frame_rgb.copy(),),
                    daemon=True
                )

                hilo.start()

        # OBTENER LA ULTIMA PREDICCION DISPONIBLE
        with bloqueo:

            predicciones = datos["prediccion"]
            error = datos["error"]

        if error is not None:

            resultado.config(
                text="Error al analizar el fotograma",
                fg="red"
            )

            probabilidades_label.config(text="")

        elif predicciones is None:

            resultado.config(
                text="Analizando primer fotograma...",
                fg="blue"
            )

        else:

            indice = int(np.argmax(predicciones))

            confianza = float(
                predicciones[indice]
            ) * 100

            categoria = CATEGORIAS[indice]

            resultado.config(
                text=f"Detectado: {categoria.upper()} ({confianza:.2f}%)",
                fg="blue"
            )

            texto_probabilidades = " | ".join(
                [
                    f"{CATEGORIAS[i]}: {predicciones[i] * 100:.1f}%"
                    for i in range(len(CATEGORIAS))
                ]
            )

            probabilidades_label.config(
                text=texto_probabilidades
            )

        # AJUSTAR TAMAÑO DE VISUALIZACION
        alto, ancho = frame_rgb.shape[:2]

        escala = min(
            960 / ancho,
            540 / alto,
            1.0
        )

        nuevo_ancho = int(ancho * escala)
        nuevo_alto = int(alto * escala)

        frame_mostrar = cv2.resize(
            frame_rgb,
            (nuevo_ancho, nuevo_alto),
            interpolation=cv2.INTER_AREA
        )

        imagen_mostrar = Image.fromarray(
            frame_mostrar
        )

        imagen_tk = ImageTk.PhotoImage(
            imagen_mostrar
        )

        panel_video.config(
            image=imagen_tk
        )

        panel_video.image = imagen_tk

        estado.config(
            text=f"Fotograma: {contador_frames} | Analizando 1 de cada {FRAME_SKIP}"
        )

        # CONTINUAR REPRODUCCION
        ventana.after(
            intervalo,
            reproducir
        )

    reproducir()

    ventana.mainloop()

    if captura.isOpened():
        captura.release()

 # 10. PROGRAMA PRINCIPAL
def main():

    print(" DETECTOR DE CATÁSTROFES NATURALES")

    modelo = obtener_modelo()

    print("\nSelecciona el video que deseas analizar.")

    ventana, ruta_video = seleccionar_video()

    if not ruta_video:

        print("\nNo seleccionaste ningún video.")

        return

    print("\nVideo seleccionado:")
    print(ruta_video)

    analizar_video(
        modelo,
        ventana,
        ruta_video
    )

if __name__ == "__main__":
    main()