import os
import re
import cv2
import numpy as np
from skimage.transform import resize
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report

import keras
import tensorflow as tf
from tensorflow.keras.utils import to_categorical
from tensorflow.keras.models import Sequential, load_model
from tensorflow.keras.layers import (
    Conv2D,
    MaxPooling2D,
    Dense,
    Dropout,
    Flatten,
    LeakyReLU,
)

# 0. RUTAS
RUTAS_CLASES = {
    "desconocido": r"C:\Users\lalov\OneDrive\Documentos\Semestre 9\IA\jude",
    "lalo": r"C:\Users\lalov\OneDrive\Documentos\Semestre 9\IA\lalo",
}

IMG_H, IMG_W, IMG_C = 128, 128, 3

INIT_LR = 1e-3
epochs = 20
batch_size = 64

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "desconocido.h5")

ENTRENAR_SI_NO_EXISTE = True
FORZAR_REENTRENAMIENTO = False


# 1. IMÁGENES 
def cargar_dataset(rutas_clases):
    images = []
    labels = []
    clases = []

    print("Leyendo imágenes de las carpetas...")
    for indice, (nombre_clase, carpeta) in enumerate(rutas_clases.items()):
        if not os.path.isdir(carpeta):
            raise FileNotFoundError(f"No existe la carpeta: {carpeta}")

        clases.append(nombre_clase)
        cant_clase = 0

        for root, _, filenames in os.walk(carpeta):
            for filename in sorted(filenames):
                if re.search(r"\.(jpg|jpeg|png|bmp|tiff)$", filename, re.IGNORECASE):
                    filepath = os.path.join(root, filename)
                    img_bgr = cv2.imread(filepath)
                    if img_bgr is None:
                        continue
                    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
                    if img_rgb.ndim == 3 and img_rgb.shape[2] == 3:
                        img_resized = resize(
                            img_rgb,
                            (IMG_H, IMG_W),
                            anti_aliasing=True,
                            clip=False,
                            preserve_range=True,
                        )
                        images.append(img_resized)
                        labels.append(indice)
                        cant_clase += 1

        print(f"Clase {indice} ({nombre_clase}): {cant_clase} imágenes")

    if len(images) == 0:
        raise ValueError("No se encontraron imágenes válidas en las carpetas indicadas.")

    X = np.array(images, dtype=np.uint8)
    y = np.array(labels)
    n_classes = len(np.unique(y))

    print("Número de clases (salidas):", n_classes)
    print("Clases:", clases)
    print("Forma de X:", X.shape)
    print("Cantidad de etiquetas creadas:", len(y))
    return X, y, clases, n_classes


# 2. DEFINIR CNN 
def construir_modelo(n_classes):
    model = Sequential([

        Conv2D(
            32,
            kernel_size=(3, 3),
            activation="linear",
            padding="same",
            input_shape=(IMG_H, IMG_W, IMG_C),
        ),
        LeakyReLU(alpha=0.1),
        MaxPooling2D((2, 2), padding="same"),
        Dropout(0.5),
        Flatten(),

        Dense(32, activation="linear"),
        LeakyReLU(alpha=0.1),
        Dropout(0.5),

        Dense(n_classes, activation="softmax"),
    ])

    model.compile(
        loss=keras.losses.categorical_crossentropy,
        optimizer=tf.keras.optimizers.SGD(
            learning_rate=INIT_LR, decay=INIT_LR / 100
        ),
        metrics=["accuracy"],
    )

    model.summary()
    return model


# 3. ENTRENAMIENTO
def entrenar_y_evaluar():
    X, y, clases, n_classes = cargar_dataset(RUTAS_CLASES)
 
    train_X, test_X, train_Y, test_Y = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    print("Train:", train_X.shape, train_Y.shape)
    print("Test :", test_X.shape, test_Y.shape)

     
    train_X = train_X.astype("float32") / 255.0
    test_X = test_X.astype("float32") / 255.0

    train_Y_one_hot = to_categorical(train_Y, num_classes=n_classes)
    test_Y_one_hot = to_categorical(test_Y, num_classes=n_classes)
 
    train_X, valid_X, train_label, valid_label = train_test_split(
        train_X,
        train_Y_one_hot,
        test_size=0.2,
        random_state=13,
        stratify=train_Y,
    )
    print(train_X.shape, valid_X.shape, train_label.shape, valid_label.shape)

    model = construir_modelo(n_classes)

    model.fit(
        train_X,
        train_label,
        batch_size=batch_size,
        epochs=epochs,
        verbose=1,
        validation_data=(valid_X, valid_label),
    )

    model.save(MODEL_PATH)
    print("Modelo guardado en", MODEL_PATH)

    test_eval = model.evaluate(test_X, test_Y_one_hot, verbose=1)
    print("Test loss:", test_eval[0])
    print("Test accuracy:", test_eval[1])

    probs = model.predict(test_X)
    predicted_classes = np.argmax(probs, axis=1)
    print(
        classification_report(
            test_Y, predicted_classes, target_names=clases, zero_division=0
        )
    )

    return model, clases


# 4. PREDECIR 
def predecir_rostro(model, rostro_bgr, clases):
    rostro_rgb = cv2.cvtColor(rostro_bgr, cv2.COLOR_BGR2RGB)
    rostro_resized = resize(
        rostro_rgb,
        (IMG_H, IMG_W),
        anti_aliasing=True,
        clip=False,
        preserve_range=True,
    )
    x_img = np.expand_dims(rostro_resized.astype("float32") / 255.0, axis=0)
    probs = model.predict(x_img, verbose=0)[0]
    idx = int(np.argmax(probs))
    return clases[idx], float(probs[idx]), probs


# 5. CÁMARA
def ejecutar_camara(model, clases):
    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml"
    )
    if face_cascade.empty():
        raise RuntimeError("No se pudo cargar haarcascade_frontalface_alt2.xml")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("No se pudo abrir la cámara.")

    print("Cámara iniciada. Presiona 'q' o 'ESC' para salir.")

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            rostros = face_cascade.detectMultiScale(
                gray, scaleFactor=1.2, minNeighbors=5, minSize=(40, 40)
            )

            for (x, y, w, h) in rostros:
                rostro_bgr = frame[y : y + h, x : x + w]
                if rostro_bgr.size == 0:
                    continue

                nombre, conf, probs = predecir_rostro(model, rostro_bgr, clases)
                texto = f"{nombre} ({conf * 100:.1f}%)"

                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(
                    frame,
                    texto,
                    (x, max(y - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    (0, 255, 0),
                    2,
                )

            cv2.imshow("Reconocimiento de rostro", frame)

            tecla = cv2.waitKey(1) & 0xFF
            if tecla == ord("q") or tecla == 27:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()


def main():
    clases = list(RUTAS_CLASES.keys())

    if os.path.exists(MODEL_PATH) and not FORZAR_REENTRENAMIENTO:
        print("Cargando modelo existente desde", MODEL_PATH)
        model = load_model(MODEL_PATH)
    elif ENTRENAR_SI_NO_EXISTE or FORZAR_REENTRENAMIENTO:
        model, clases = entrenar_y_evaluar()
    else:
        raise FileNotFoundError(f"No existe el modelo en {MODEL_PATH}")

    ejecutar_camara(model, clases)


if __name__ == "__main__":
    main()