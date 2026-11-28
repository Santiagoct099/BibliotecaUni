# Biblioteca Raíces

Proyecto de software - Actividad 4

En este proyecto hicimos una página para una biblioteca pequeña. La idea es que una persona pueda entrar, mirar los libros y saber si están disponibles sin tener que crear una cuenta. Si quiere apartar alguno, se registra, lo agrega al carrito y confirma la reserva con un pago de prueba.

También dejamos una parte para el administrador, desde donde se pueden registrar libros, revisar préstamos, administrar usuarios y consultar los movimientos de contabilidad.

**Importante:** Biblioteca Raíces es un ejemplo para la clase, no una biblioteca real. Los libros y sus autores sí existen, pero la cantidad de ejemplares y los cobros son inventados para demostrar el funcionamiento. **No se hace ningún pago con dinero real.**

## Cómo abrir el proyecto

Necesitas tener instalado **Python 3.10 o superior**.

1. Descarga y descomprime la carpeta del proyecto.
2. Abre una terminal dentro de `biblioteca_raices_estudiante`.
3. Escribe:

   ```bash
   python servidor.py
   ```

   Si usas Windows y no reconoce el comando, intenta `py servidor.py` o abre el archivo `iniciar_windows.bat`.
4. Entra a **http://127.0.0.1:5000** desde el navegador.
5. Para apagarlo, regresa a la terminal y presiona `Ctrl + C`.

No es necesario instalar paquetes adicionales con `pip` ni con `npm`.

## Cuentas para hacer las pruebas

| Cuenta | Correo | Clave |
| Lector | `lector@raices.local` | `LectorDemo2026!` |
| Administrador | `admin@raices.local` | `AdminDemo2026!` |

### Reglas sencillas que usamos

- Cada lector puede tener máximo **tres** reservas o préstamos activos.
- Un libro apartado debe recogerse dentro de **tres días**.
- Después de entregarlo, el préstamo dura **siete días**.
- Si un lector tiene un préstamo vencido, no puede confirmar otro hasta devolverlo.
- El valor de **$3.000 COP por libro** es únicamente para simular el pago.

Estos tiempos y valores son supuestos de nuestro prototipo. No representan las normas de una biblioteca existente.

## ¿Dónde está cada parte?

```text
servidor.py                 Reglas del sistema y guardado de información
web/index.html              Estructura de la página
web/styles.css              Colores, tamaños y diseño
web/app.js                  Botones, pantallas y acciones del usuario
data/                      Carpeta de la base de datos
tests/test_prototipo.py     Pruebas de las funciones principales
Prototipado/                   Imágenes del prototipado
ACTIVIDAD_4.md              Explicación de la actividad
CAMBIOS_DE_ALCANCE.md       Cambios respecto a la actividad 2
MANUAL_USUARIO.md           Pasos para usar la biblioteca
MANUAL_TECNICO.md           Explicación sencilla del código
```

La base de datos se llama `data/biblioteca.sqlite3` y se crea sola la primera vez que se inicia el programa.

## Pruebas

Si quieres revisar que las funciones principales estén bien, ejecuta:

```bash
python -m unittest discover -s tests -v
```

Son diez pruebas. Entre otras cosas revisan registro, carrito, devolución de libros, fechas de vencimiento, permisos del administrador y recuperación de una copia de seguridad.