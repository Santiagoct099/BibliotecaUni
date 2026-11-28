#!/usr/bin/env python3
"""Servidor de Biblioteca Raíces.

Por aquí llegan las peticiones de la página, se guardan los datos y
se revisa que no se aparten libros que ya están ocupados.
Para probarlo en el computador: python servidor.py
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from contextlib import closing
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

CARPETA_PROYECTO = Path(__file__).resolve().parent
CARPETA_WEB = CARPETA_PROYECTO / 'web'
ARCHIVO_BD = CARPETA_PROYECTO / 'data' / 'biblioteca.sqlite3'
HORA_COLOMBIA = timezone(timedelta(hours=-5), name='America/Bogota')  # Usamos hora de Colombia para los préstamos
COSTO_APARTADO = 3000  # COP simulados por reserva; no corresponde a una tarifa real.
MAXIMO_PRESTAMOS = 3
DIAS_PRESTAMO = 7
DIAS_RECOGIDA = 3
DIAS_SESION = 7

LIBROS_COLOMBIANOS = [
    ('Cien años de soledad', 'Gabriel García Márquez', 'Realismo mágico', 1967, 'Un recorrido literario por Macondo, la memoria y las generaciones de una familia.', 'bosque', 5, 1),
    ('El amor en los tiempos del cólera', 'Gabriel García Márquez', 'Clásicos', 1985, 'Una historia sobre el amor, el paso del tiempo y las decisiones de una vida.', 'coral', 4, 1),
    ('Crónica de una muerte anunciada', 'Gabriel García Márquez', 'Clásicos', 1981, 'Una novela breve que reconstruye las circunstancias de una muerte anunciada.', 'mostaza', 3, 1),
    ('Delirio', 'Laura Restrepo', 'Novela contemporánea', 2004, 'Una narración que cruza la intimidad familiar con tensiones de la sociedad colombiana.', 'vino', 4, 1),
    ('El olvido que seremos', 'Héctor Abad Faciolince', 'Memoria', 2006, 'Un testimonio literario de los vínculos familiares y la memoria.', 'azul', 5, 1),
    ('El ruido de las cosas al caer', 'Juan Gabriel Vásquez', 'Novela contemporánea', 2011, 'Una novela que observa las huellas del pasado en la vida de sus personajes.', 'petroleo', 3, 1),
    ('La perra', 'Pilar Quintana', 'Novela contemporánea', 2017, 'Una historia intensa situada en un entorno del Pacífico colombiano.', 'terracota', 4, 1),
    ('María', 'Jorge Isaacs', 'Clásicos', 1867, 'Un clásico de la literatura colombiana ambientado en el Valle del Cauca.', 'lavanda', 3, 0),
    ('La vorágine', 'José Eustasio Rivera', 'Clásicos', 1924, 'Una novela fundamental que explora el viaje, la selva y sus conflictos.', 'verde', 4, 1),
    ('¡Que viva la música!', 'Andrés Caicedo', 'Narrativa urbana', 1977, 'Una novela emblemática de juventud, ciudad y cultura musical.', 'coral', 2, 0),
    ('Los abismos', 'Pilar Quintana', 'Novela contemporánea', 2021, 'Una mirada a los vínculos y tensiones familiares desde una voz infantil.', 'crema', 3, 0),
    ('La virgen de los sicarios', 'Fernando Vallejo', 'Narrativa urbana', 1994, 'Una novela crítica ambientada en la Medellín de finales del siglo XX.', 'ciruela', 3, 0),
    ('Changó, el gran putas', 'Manuel Zapata Olivella', 'Clásicos', 1983, 'Una obra épica sobre historia, diáspora y memoria afrodescendiente.', 'mostaza', 2, 0),
    ('En diciembre llegaban las brisas', 'Marvel Moreno', 'Novela contemporánea', 1987, 'Una novela que explora las vidas y relaciones de distintas mujeres.', 'azul', 3, 0),
    ('La marquesa de Yolombó', 'Tomás Carrasquilla', 'Clásicos', 1928, 'Un relato histórico y literario de costumbres de Antioquia.', 'verde', 2, 0),
    ('Los ejércitos', 'Evelio Rosero', 'Novela contemporánea', 2006, 'Una narración sobre el impacto de la violencia en una comunidad.', 'vino', 3, 0),
    ('La forma de las ruinas', 'Juan Gabriel Vásquez', 'Novela contemporánea', 2015, 'Una novela que entrelaza memoria, interpretación e historia.', 'lavanda', 3, 0),
    ('Los funerales de la Mamá Grande', 'Gabriel García Márquez', 'Cuentos', 1962, 'Relatos del universo literario de García Márquez.', 'petroleo', 2, 0),
]


def hoy():
    return datetime.now(HORA_COLOMBIA).date()


def fecha_actual_con_hora():
    return datetime.now(HORA_COLOMBIA).strftime('%Y-%m-%d %H:%M:%S')


def fecha_despues_de(dias):
    return (hoy() + timedelta(days=dias)).isoformat()


def guardar_clave_segura(contrasena):
    sal = secrets.token_bytes(16)
    resumen_clave = hashlib.pbkdf2_hmac('sha256', contrasena.encode('utf-8'), sal, 250_000)
    return 'pbkdf2_sha256$250000$' + sal.hex() + '$' + resumen_clave.hex()


def comprobar_clave(contrasena, contrasena_guardada):
    try:
        algoritmo, rondas, sal, resumen_clave = contrasena_guardada.split('$')
        if algoritmo != 'pbkdf2_sha256':
            return False
        intento = hashlib.pbkdf2_hmac('sha256', contrasena.encode('utf-8'), bytes.fromhex(sal), int(rondas))
        return hmac.compare_digest(intento, bytes.fromhex(resumen_clave))
    except (ValueError, AttributeError):
        return False


def abrir_bd(ruta_bd):
    base_de_datos = sqlite3.connect(str(ruta_bd), timeout=10, isolation_level=None)
    base_de_datos.row_factory = sqlite3.Row
    base_de_datos.execute('PRAGMA foreign_keys=ON')
    base_de_datos.execute('PRAGMA busy_timeout=10000')
    return base_de_datos


ESTRUCTURA_BD = '''
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'lector' CHECK(role IN ('lector','admin')),
  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS books (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  author TEXT NOT NULL,
  category TEXT NOT NULL,
  year INTEGER,
  description TEXT NOT NULL DEFAULT '',
  theme TEXT NOT NULL DEFAULT 'bosque',
  total_copies INTEGER NOT NULL DEFAULT 1 CHECK(total_copies>=0),
  available_copies INTEGER NOT NULL DEFAULT 1 CHECK(available_copies>=0),
  featured INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  CHECK(available_copies<=total_copies)
);
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token_hash TEXT NOT NULL UNIQUE,
  csrf_token TEXT NOT NULL,
  user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cart_items (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  added_at TEXT NOT NULL,
  PRIMARY KEY (user_id, book_id)
);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  reference TEXT NOT NULL UNIQUE,
  amount_cop INTEGER NOT NULL,
  payment_method TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'aprobado',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reservations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  book_id INTEGER NOT NULL REFERENCES books(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'reservada' CHECK(status IN ('reservada','prestada','devuelta','cancelada','expirada')),
  reserved_at TEXT NOT NULL,
  pickup_deadline TEXT NOT NULL,
  loaned_at TEXT,
  due_at TEXT,
  returned_at TEXT
);
CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  reference TEXT NOT NULL,
  amount_cop INTEGER NOT NULL,
  method TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'aprobado',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_reservations_user_status ON reservations(user_id,status);
CREATE INDEX IF NOT EXISTS ix_reservations_book_status ON reservations(book_id,status);
CREATE INDEX IF NOT EXISTS ix_transactions_created_at ON transactions(created_at);
'''


def preparar_bd(ruta_bd, poner_datos_ejemplo=True):
    ruta_bd = Path(ruta_bd)
    ruta_bd.parent.mkdir(parents=True, exist_ok=True)
    with closing(abrir_bd(ruta_bd)) as base_de_datos:
        base_de_datos.executescript(ESTRUCTURA_BD)
        if poner_datos_ejemplo and base_de_datos.execute('SELECT COUNT(*) FROM books').fetchone()[0] == 0:
            ahora = fecha_actual_con_hora()
            base_de_datos.executemany('''INSERT INTO books
            (title,author,category,year,description,theme,total_copies,available_copies,featured,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)''',
            [(titulo,autor,categoria,anio,descripcion,color,copias,copias,destacado,ahora)
             for titulo,autor,categoria,anio,descripcion,color,copias,destacado in LIBROS_COLOMBIANOS])
        if poner_datos_ejemplo and base_de_datos.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0:
            base_de_datos.executemany('''INSERT INTO users (name,email,password_hash,role,active,created_at)
                                VALUES (?,?,?,?,?,?)''', [
                ('Administración Demo', 'admin@raices.local', guardar_clave_segura('AdminDemo2026!'), 'admin', 1, fecha_actual_con_hora()),
                ('Lectora de Prueba', 'lector@raices.local', guardar_clave_segura('LectorDemo2026!'), 'lector', 1, fecha_actual_con_hora()),
            ])
        base_de_datos.commit()


def pasar_a_diccionario(fila):
    return dict(fila) if fila is not None else None


def vencimiento_sesion():
    return (datetime.now(HORA_COLOMBIA) + timedelta(days=DIAS_SESION)).strftime('%Y-%m-%d %H:%M:%S')


def crear_sesion(base_de_datos, id_usuario=None):
    token = secrets.token_urlsafe(32)
    codigo_csrf = secrets.token_urlsafe(24)
    base_de_datos.execute('INSERT INTO sessions(token_hash,csrf_token,user_id,expires_at) VALUES(?,?,?,?)',
               (hashlib.sha256(token.encode()).hexdigest(), codigo_csrf, id_usuario, vencimiento_sesion()))
    return token, codigo_csrf


def liberar_reservas_vencidas(base_de_datos):
    # Cuando una reserva no se recoge a tiempo, liberamos ese ejemplar.
    vencidas = base_de_datos.execute('''SELECT id,book_id FROM reservations WHERE status='reservada' AND pickup_deadline < ?''', (hoy().isoformat(),)).fetchall()
    if not vencidas:
        return
    base_de_datos.execute('BEGIN IMMEDIATE')
    try:
        for reserva in vencidas:
            actualizada = base_de_datos.execute('UPDATE reservations SET status=? WHERE id=? AND status=?', ('expirada', reserva['id'], 'reservada'))
            if actualizada.rowcount:
                base_de_datos.execute('UPDATE books SET available_copies=available_copies+1 WHERE id=?', (reserva['book_id'],))
        base_de_datos.commit()
    except Exception:
        base_de_datos.rollback()
        raise


class ErrorDeLaAplicacion(Exception):
    def __init__(self, mensaje, estado=400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.estado = estado


class ServidorBiblioteca(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_cls, ruta_bd=ARCHIVO_BD):
        self.ruta_bd = Path(ruta_bd)
        preparar_bd(self.ruta_bd)
        super().__init__(server_address, handler_cls)


class ManejadorBiblioteca(BaseHTTPRequestHandler):
    server_version = 'BibliotecaRaices/1.0'

    def log_message(self, formato, *args):
        if os.environ.get('RAICES_QUIET') != '1':
            super().log_message(formato, *args)

    def base_de_datos(self):
        if not hasattr(self, '_db'):
            self._db = abrir_bd(self.server.ruta_bd)
        return self._db

    def finish(self):
        try:
            super().finish()
        finally:
            if hasattr(self, '_db'):
                self._db.close()

    def enviar_encabezados(self, codigo, tipo_contenido='application/json; charset=utf-8', tamano=None, otros_encabezados=None):
        self.send_response(int(codigo))
        self.send_header('Content-Type', tipo_contenido)
        self.send_header('Cache-Control', 'no-store' if '/api/' in self.path else 'public, max-age=120')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'strict-origin-when-cross-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        if tamano is not None:
            self.send_header('Content-Length', str(tamano))
        if otros_encabezados:
            for clave,valor_aux in otros_encabezados.items():
                self.send_header(clave, valor_aux)
        self.end_headers()

    def responder_json(self, respuesta, codigo=200, otros_encabezados=None):
        contenido = json.dumps(respuesta, ensure_ascii=False, default=str).encode('utf-8')
        self.enviar_encabezados(codigo, tamano=len(contenido), otros_encabezados=otros_encabezados)
        self.wfile.write(contenido)

    def enviar_descarga(self, datos, formato_archivo, nombre_archivo):
        self.enviar_encabezados(200, formato_archivo, tamano=len(datos), otros_encabezados={
            'Content-Disposition': f'attachment; filename="{nombre_archivo}"'
        })
        self.wfile.write(datos)

    def sesion_actual(self, crear_sesion_invitado=False):
        texto_cookies = self.headers.get('Cookie','')
        cookies = SimpleCookie()
        try:
            cookies.load(texto_cookies)
        except Exception:
            pass
        cookie_sesion = cookies.get('raices_session')
        token = cookie_sesion.value if cookie_sesion else None
        sesion = None
        if token:
            sesion = self.base_de_datos().execute('''SELECT s.*,u.id as uid,u.name,u.email,u.role,u.active
                FROM sessions s LEFT JOIN users u ON s.user_id=u.id
                WHERE s.token_hash=? AND s.expires_at > ?''',
                (hashlib.sha256(token.encode()).hexdigest(), fecha_actual_con_hora())).fetchone()
        if not sesion and crear_sesion_invitado:
            token, codigo_csrf = crear_sesion(self.base_de_datos())
            self.base_de_datos().commit()
            self._new_cookie = token
            sesion = self.base_de_datos().execute('SELECT * FROM sessions WHERE token_hash=?',
                (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        return sesion

    def usuario_actual(self, obligatorio=False, administrador=False):
        sesion = self.sesion_actual()
        usuario_actual = None
        if sesion and sesion['user_id'] and sesion['active'] == 1:
            usuario_actual = {'id':sesion['uid'], 'name':sesion['name'], 'email':sesion['email'], 'role':sesion['role']}
        if obligatorio and usuario_actual is None:
            raise ErrorDeLaAplicacion('Inicia sesión para continuar.', 401)
        if administrador and (usuario_actual is None or usuario_actual['role'] != 'admin'):
            raise ErrorDeLaAplicacion('Acceso restringido al administrador.', 403)
        return usuario_actual

    def comprobar_token_seguridad(self):
        sesion = self.sesion_actual()
        if not sesion or not hmac.compare_digest(sesion['csrf_token'], self.headers.get('X-CSRF-Token','')):
            raise ErrorDeLaAplicacion('No se pudo validar la sesión. Actualiza la página.', 403)

    def leer_datos(self):
        if 'application/json' not in self.headers.get('Content-Type',''):
            raise ErrorDeLaAplicacion('Se requiere JSON en la solicitud.', 415)
        try:
            cantidad = int(self.headers.get('Content-Length','0'))
        except ValueError:
            raise ErrorDeLaAplicacion('Solicitud inválida.')
        if cantidad <= 0 or cantidad > 30_000:
            raise ErrorDeLaAplicacion('El contenido de la solicitud es inválido o demasiado grande.')
        try:
            return json.loads(self.rfile.read(cantidad).decode('utf-8'))
        except (UnicodeError, ValueError):
            raise ErrorDeLaAplicacion('El JSON recibido no es válido.')

    def armar_cookie(self, token):
        # La cookie se usa para recordar quién inició sesión.
        seguro = '; Secure' if os.environ.get('RAICES_HTTPS') == '1' else ''
        return f'raices_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={DIAS_SESION*86400}{seguro}'

    def atender_ruta(self, metodo):
        ruta_separada = urlparse(self.path)
        path = ruta_separada.path.rstrip('/') or '/'
        filtros = parse_qs(ruta_separada.query)
        if not path.startswith('/api/') and path != '/api':
            if metodo != 'GET':
                raise ErrorDeLaAplicacion('Ruta no encontrada.', 404)
            return self.mostrar_archivo_web(path)
        if metodo in ('POST','PATCH','DELETE'):
            self.comprobar_token_seguridad()
        if metodo == 'GET' and path == '/api/session':
            sesion = self.sesion_actual(crear_sesion_invitado=True)
            usuario_actual = self.usuario_actual()
            headers = {'Set-Cookie': self.armar_cookie(self._new_cookie)} if hasattr(self,'_new_cookie') else None
            return self.responder_json({'user':usuario_actual,'csrf':sesion['csrf_token'],'demo':True,'fee_cop':COSTO_APARTADO}, otros_encabezados=headers)
        if metodo == 'POST' and path == '/api/register':
            return self.registrar_usuario()
        if metodo == 'POST' and path == '/api/login':
            return self.entrar()
        if metodo == 'POST' and path == '/api/logout':
            sesion = self.sesion_actual()
            if sesion:
                self.base_de_datos().execute('DELETE FROM sessions WHERE id=?', (sesion['id'],))
                self.base_de_datos().commit()
            return self.responder_json({'ok': True}, otros_encabezados={'Set-Cookie':'raices_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0'})
        if metodo == 'GET' and path == '/api/catalog':
            return self.mostrar_catalogo(filtros)
        if metodo == 'GET' and path == '/api/cart':
            return self.mostrar_carrito()
        if metodo == 'POST' and path == '/api/cart':
            return self.agregar_al_carrito()
        if metodo == 'DELETE' and path.startswith('/api/cart/'):
            return self.quitar_del_carrito(path.split('/')[-1])
        if metodo == 'POST' and path == '/api/checkout':
            return self.terminar_reserva()
        if metodo == 'GET' and path == '/api/my/reservations':
            return self.ver_mis_prestamos()
        if metodo == 'POST' and path.startswith('/api/my/reservations/') and path.endswith('/cancel'):
            return self.cancelar_mi_reserva(path.split('/')[-2])
        if path.startswith('/api/admin/'):
            self.usuario_actual(obligatorio=True, administrador=True)
            if metodo == 'GET' and path == '/api/admin/summary': return self.resumen_administrador()
            if metodo == 'GET' and path == '/api/admin/users': return self.usuarios_administrador()
            if metodo == 'PATCH' and path.startswith('/api/admin/users/'):
                return self.editar_usuario_administrador(path.split('/')[-1])
            if metodo == 'GET' and path == '/api/admin/books': return self.libros_administrador()
            if metodo == 'POST' and path == '/api/admin/books': return self.crear_libro_administrador()
            if metodo == 'PATCH' and path.startswith('/api/admin/books/'):
                return self.editar_libro_administrador(path.split('/')[-1])
            if metodo == 'GET' and path == '/api/admin/reservations': return self.prestamos_administrador()
            if metodo == 'PATCH' and path.startswith('/api/admin/reservations/'):
                return self.cambiar_prestamo_administrador(path.split('/')[-1])
            if metodo == 'GET' and path == '/api/admin/accounting': return self.ver_contabilidad()
            if metodo == 'GET' and path == '/api/admin/accounting/export': return self.descargar_contabilidad()
            if metodo == 'GET' and path == '/api/admin/backup': return self.descargar_respaldo()
            if metodo == 'POST' and path == '/api/admin/backup/verify': return self.verificar_respaldo()
        raise ErrorDeLaAplicacion('Ruta no encontrada.', 404)

    def mostrar_archivo_web(self, path):
        archivos_validos = {'/':'index.html', '/index.html':'index.html', '/styles.css':'styles.css', '/app.js':'app.js'}
        if path not in archivos_validos:
            raise ErrorDeLaAplicacion('Página no encontrada.',404)
        archivo = CARPETA_WEB / archivos_validos[path]
        tipo_contenido = 'text/html; charset=utf-8' if archivo.suffix == '.html' else ('text/css; charset=utf-8' if archivo.suffix == '.css' else 'application/javascript; charset=utf-8')
        contenido=archivo.read_bytes()
        self.enviar_encabezados(200, tipo_contenido, tamano=len(contenido))
        self.wfile.write(contenido)

    def registrar_usuario(self):
        datos=self.leer_datos()
        nombre=str(datos.get('name','')).strip()
        correo=str(datos.get('email','')).strip().lower()
        contrasena=str(datos.get('password',''))
        if len(nombre) < 2 or len(nombre) > 90:
            raise ErrorDeLaAplicacion('Ingresa un nombre entre 2 y 90 caracteres.')
        if len(correo)>180 or '@' not in correo or '.' not in correo.split('@')[-1]:
            raise ErrorDeLaAplicacion('Ingresa un correo electrónico válido.')
        if len(contrasena)<8 or len(contrasena)>128:
            raise ErrorDeLaAplicacion('La contraseña debe tener entre 8 y 128 caracteres.')
        base_de_datos=self.base_de_datos()
        try:
            cursor=base_de_datos.execute('INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)',
                           (nombre,correo,guardar_clave_segura(contrasena),'lector',fecha_actual_con_hora()))
            base_de_datos.commit()
        except sqlite3.IntegrityError:
            raise ErrorDeLaAplicacion('Este correo ya está registrado. Inicia sesión.',409)
        return self.cambiar_sesion(cursor.lastrowid, 201)

    def entrar(self):
        datos=self.leer_datos()
        correo=str(datos.get('email','')).strip().lower()
        contrasena=str(datos.get('password',''))
        fila=self.base_de_datos().execute('SELECT * FROM users WHERE email=?',(correo,)).fetchone()
        if not fila or not comprobar_clave(contrasena,fila['password_hash']):
            raise ErrorDeLaAplicacion('Correo o contraseña incorrectos.',401)
        if not fila['active']:
            raise ErrorDeLaAplicacion('Esta cuenta está suspendida. Contacta al administrador.',403)
        return self.cambiar_sesion(fila['id'],200)

    def cambiar_sesion(self,id_usuario,estado):
        base_de_datos=self.base_de_datos()
        anterior=self.sesion_actual()
        if anterior:
            base_de_datos.execute('DELETE FROM sessions WHERE id=?',(anterior['id'],))
        token,codigo_csrf=crear_sesion(base_de_datos,id_usuario)
        base_de_datos.commit()
        fila=base_de_datos.execute('SELECT id,name,email,role FROM users WHERE id=?',(id_usuario,)).fetchone()
        return self.responder_json({'ok':True,'user':pasar_a_diccionario(fila),'csrf':codigo_csrf},estado,
                              otros_encabezados={'Set-Cookie':self.armar_cookie(token)})

    def mostrar_catalogo(self,filtros):
        busqueda=(filtros.get('search',[''])[0] or '').strip()[:120]
        categoria=(filtros.get('category',[''])[0] or '').strip()[:70]
        sql='SELECT * FROM books WHERE 1=1'
        valores=[]
        if busqueda:
            sql+=' AND (title LIKE ? OR author LIKE ? OR category LIKE ?)'
            valores.extend([f'%{busqueda}%']*3)
        if categoria and categoria!='Todos':
            sql+=' AND category=?'; valores.append(categoria)
        sql+=' ORDER BY featured DESC, id ASC'
        libros=[pasar_a_diccionario(registro) for registro in self.base_de_datos().execute(sql,valores).fetchall()]
        cats=[pasar_a_diccionario(registro) for registro in self.base_de_datos().execute('SELECT category,COUNT(*) as total FROM books GROUP BY category ORDER BY total DESC, category').fetchall()]
        return self.responder_json({'books':libros,'categories':cats,'total':len(libros)})

    def mostrar_carrito(self):
        lector=self.usuario_actual(obligatorio=True)
        filas=self.base_de_datos().execute('''SELECT b.* FROM cart_items c JOIN books b ON c.book_id=b.id
                                   WHERE c.user_id=? ORDER BY c.added_at DESC''',(lector['id'],)).fetchall()
        return self.responder_json({'items':[pasar_a_diccionario(registro) for registro in filas],'total_cop':len(filas)*COSTO_APARTADO})

    def agregar_al_carrito(self):
        lector=self.usuario_actual(obligatorio=True)
        datos=self.leer_datos()
        try: id_libro=int(datos.get('book_id'))
        except (TypeError,ValueError): raise ErrorDeLaAplicacion('Libro inválido.')
        base_de_datos=self.base_de_datos()
        libro=base_de_datos.execute('SELECT * FROM books WHERE id=?',(id_libro,)).fetchone()
        if not libro: raise ErrorDeLaAplicacion('Este libro no existe.',404)
        if libro['available_copies']<=0: raise ErrorDeLaAplicacion('Este libro no tiene ejemplares disponibles.',409)
        cantidad=base_de_datos.execute('SELECT COUNT(*) FROM cart_items WHERE user_id=?',(lector['id'],)).fetchone()[0]
        if cantidad>=MAXIMO_PRESTAMOS and not base_de_datos.execute('SELECT 1 FROM cart_items WHERE user_id=? AND book_id=?',(lector['id'],id_libro)).fetchone():
            raise ErrorDeLaAplicacion(f'El carrito admite hasta {MAXIMO_PRESTAMOS} títulos por reserva.',409)
        base_de_datos.execute('INSERT OR IGNORE INTO cart_items(user_id,book_id,added_at) VALUES(?,?,?)',(lector['id'],id_libro,fecha_actual_con_hora()))
        base_de_datos.commit()
        return self.mostrar_carrito()

    def quitar_del_carrito(self,id_en_texto):
        lector=self.usuario_actual(obligatorio=True)
        try: id_libro=int(id_en_texto)
        except ValueError: raise ErrorDeLaAplicacion('Libro inválido.')
        self.base_de_datos().execute('DELETE FROM cart_items WHERE user_id=? AND book_id=?',(lector['id'],id_libro))
        self.base_de_datos().commit()
        return self.mostrar_carrito()

    # Aquí se crea la reserva después de aprobar el pago de práctica.
    def terminar_reserva(self):
        lector=self.usuario_actual(obligatorio=True)
        datos=self.leer_datos()
        metodo=str(datos.get('method',''))
        if metodo not in ('pse_demo','tarjeta_demo','efectivo_demo'):
            raise ErrorDeLaAplicacion('Selecciona un método de pago de demostración.')
        if bool(datos.get('simulate_failure')):
            raise ErrorDeLaAplicacion('Pago de prueba rechazado. No se generó ningún cargo ni reserva.',402)
        base_de_datos=self.base_de_datos()
        base_de_datos.execute('BEGIN IMMEDIATE')
        try:
            mostrar_carrito=base_de_datos.execute('''SELECT b.* FROM cart_items c JOIN books b ON c.book_id=b.id WHERE c.user_id=? ORDER BY c.added_at''',(lector['id'],)).fetchall()
            if not mostrar_carrito: raise ErrorDeLaAplicacion('El carrito está vacío.',400)
            atrasado=base_de_datos.execute("SELECT COUNT(*) FROM reservations WHERE user_id=? AND status='prestada' AND due_at < ?",(lector['id'],hoy().isoformat())).fetchone()[0]
            # Si ya tiene un libro vencido, primero debe devolverlo.
            if atrasado: raise ErrorDeLaAplicacion('Tienes préstamos vencidos. Debes devolverlos antes de apartar otros libros.',409)
            activo=base_de_datos.execute("SELECT COUNT(*) FROM reservations WHERE user_id=? AND status IN ('reservada','prestada')",(lector['id'],)).fetchone()[0]
            # Aquí volvemos a revisar el límite por si cambió el carrito.
            if activo+len(mostrar_carrito)>MAXIMO_PRESTAMOS: raise ErrorDeLaAplicacion(f'Puedes tener máximo {MAXIMO_PRESTAMOS} reservas o préstamos activos.',409)
            for libro in mostrar_carrito:
                if libro['available_copies']<1: raise ErrorDeLaAplicacion(f'«{libro["title"]}» ya no está disponible. Retíralo del carrito.',409)
                duplicado=base_de_datos.execute("SELECT 1 FROM reservations WHERE user_id=? AND book_id=? AND status IN ('reservada','prestada')",(lector['id'],libro['id'])).fetchone()
                if duplicado: raise ErrorDeLaAplicacion(f'Ya tienes una reserva o préstamo activo de «{libro["title"]}».',409)
            referencia='RAI-'+datetime.now(HORA_COLOMBIA).strftime('%y%m%d')+'-'+secrets.token_hex(3).upper()
            valor=len(mostrar_carrito)*COSTO_APARTADO
            cursor=base_de_datos.execute('INSERT INTO orders(user_id,reference,amount_cop,payment_method,created_at) VALUES(?,?,?,?,?)',
                      (lector['id'],referencia,valor,metodo,fecha_actual_con_hora()))
            id_orden=cursor.lastrowid
            for libro in mostrar_carrito:
                base_de_datos.execute('UPDATE books SET available_copies=available_copies-1 WHERE id=? AND available_copies>0',(libro['id'],))
                base_de_datos.execute('''INSERT INTO reservations(order_id,book_id,user_id,status,reserved_at,pickup_deadline)
                              VALUES(?,?,?,'reservada',?,?)''',(id_orden,libro['id'],lector['id'],fecha_actual_con_hora(),fecha_despues_de(DIAS_RECOGIDA)))
            base_de_datos.execute('INSERT INTO transactions(order_id,reference,amount_cop,method,status,created_at) VALUES(?,?,?,?,?,?)',
                       (id_orden,referencia,valor,metodo,'aprobado',fecha_actual_con_hora()))
            base_de_datos.execute('DELETE FROM cart_items WHERE user_id=?',(lector['id'],))
            base_de_datos.commit()
            return self.responder_json({'ok':True,'reference':referencia,'order_id':id_orden,
                                   'amount_cop':valor,'pickup_deadline':fecha_despues_de(DIAS_RECOGIDA),
                                   'books':[{'title':libro['title'],'author':libro['author']} for libro in mostrar_carrito]},201)
        except Exception:
            base_de_datos.rollback()
            raise

    def ver_mis_prestamos(self):
        lector=self.usuario_actual(obligatorio=True)
        filas=self.base_de_datos().execute('''SELECT r.*,b.title,b.author,b.theme,o.reference FROM reservations r
            JOIN books b ON b.id=r.book_id JOIN orders o ON o.id=r.order_id
            WHERE r.user_id=? ORDER BY r.id DESC''',(lector['id'],)).fetchall()
        return self.responder_json({'reservations':[self.acomodar_datos_reserva(registro) for registro in filas]})

    def acomodar_datos_reserva(self,registro):
        d=pasar_a_diccionario(registro)
        d['overdue']=bool(d['status']=='prestada' and d['due_at'] and d['due_at']<hoy().isoformat())
        d['display_status']='vencida' if d['overdue'] else d['status']
        return d

    def cancelar_mi_reserva(self,id_en_texto):
        lector=self.usuario_actual(obligatorio=True)
        try: id_reserva=int(id_en_texto)
        except ValueError: raise ErrorDeLaAplicacion('Reserva inválida.')
        base_de_datos=self.base_de_datos(); base_de_datos.execute('BEGIN IMMEDIATE')
        try:
            fila=base_de_datos.execute('SELECT * FROM reservations WHERE id=? AND user_id=?',(id_reserva,lector['id'])).fetchone()
            if not fila: raise ErrorDeLaAplicacion('Reserva no encontrada.',404)
            if fila['status']!='reservada': raise ErrorDeLaAplicacion('Solo se pueden cancelar reservas pendientes de recogida.',409)
            base_de_datos.execute("UPDATE reservations SET status='cancelada' WHERE id=?",(id_reserva,))
            base_de_datos.execute('UPDATE books SET available_copies=available_copies+1 WHERE id=?',(fila['book_id'],))
            base_de_datos.commit()
        except Exception:
            base_de_datos.rollback(); raise
        return self.responder_json({'ok':True,'message':'Reserva cancelada. El pago simulado no genera reembolso real.'})

    def resumen_administrador(self):
        base_de_datos=self.base_de_datos()
        resumen={
          'books':base_de_datos.execute('SELECT COUNT(*) FROM books').fetchone()[0],
          'copies':base_de_datos.execute('SELECT COALESCE(SUM(total_copies),0) FROM books').fetchone()[0],
          'available':base_de_datos.execute('SELECT COALESCE(SUM(available_copies),0) FROM books').fetchone()[0],
          'users':base_de_datos.execute("SELECT COUNT(*) FROM users WHERE role='lector'").fetchone()[0],
          'reserved':base_de_datos.execute("SELECT COUNT(*) FROM reservations WHERE status='reservada'").fetchone()[0],
          'loaned':base_de_datos.execute("SELECT COUNT(*) FROM reservations WHERE status='prestada'").fetchone()[0],
          'overdue':base_de_datos.execute("SELECT COUNT(*) FROM reservations WHERE status='prestada' AND due_at < ?",(hoy().isoformat(),)).fetchone()[0],
          'income':base_de_datos.execute("SELECT COALESCE(SUM(amount_cop),0) FROM transactions WHERE status='aprobado'").fetchone()[0],
        }
        recientes=base_de_datos.execute('''SELECT r.*,b.title,b.author,b.theme,u.name as user_name,o.reference
            FROM reservations r JOIN books b ON b.id=r.book_id JOIN users u ON u.id=r.user_id
            JOIN orders o ON o.id=r.order_id ORDER BY r.id DESC LIMIT 6''').fetchall()
        return self.responder_json({'summary':resumen,'recent':[self.acomodar_datos_reserva(registro) for registro in recientes]})

    def usuarios_administrador(self):
        filas=self.base_de_datos().execute('''SELECT u.id,u.name,u.email,u.role,u.active,u.created_at,
            (SELECT COUNT(*) FROM reservations r WHERE r.user_id=u.id AND r.status IN ('reservada','prestada')) AS active_reservations,
            (SELECT COUNT(*) FROM orders o WHERE o.user_id=u.id) AS orders
            FROM users u ORDER BY u.id DESC''').fetchall()
        return self.responder_json({'users':[pasar_a_diccionario(registro) for registro in filas]})

    def editar_usuario_administrador(self, id_en_texto):
        yo=self.usuario_actual(obligatorio=True,administrador=True)
        try: id_usuario=int(id_en_texto)
        except ValueError: raise ErrorDeLaAplicacion('Usuario inválido.')
        datos=self.leer_datos()
        if type(datos.get('active')) is not bool:
            raise ErrorDeLaAplicacion('Indica el estado activo de la cuenta.')
        if id_usuario==yo['id']:
            raise ErrorDeLaAplicacion('No puedes suspender tu propia cuenta administrativa.',409)
        base_de_datos=self.base_de_datos()
        if not base_de_datos.execute('SELECT 1 FROM users WHERE id=?',(id_usuario,)).fetchone():
            raise ErrorDeLaAplicacion('Usuario no encontrado.',404)
        base_de_datos.execute('UPDATE users SET active=? WHERE id=?',(int(datos['active']),id_usuario))
        base_de_datos.commit()
        return self.responder_json({'ok':True})

    def libros_administrador(self):
        libros=[pasar_a_diccionario(registro) for registro in self.base_de_datos().execute('SELECT * FROM books ORDER BY id DESC')]
        return self.responder_json({'books':libros})

    def revisar_libro(self,d,anterior=None):
        titulo=str(d.get('title',anterior['title'] if anterior else '')).strip()
        autor=str(d.get('author',anterior['author'] if anterior else '')).strip()
        categoria_libro=str(d.get('category',anterior['category'] if anterior else '')).strip()
        descripcion=str(d.get('description',anterior['description'] if anterior else '')).strip()
        color=str(d.get('theme',anterior['theme'] if anterior else 'bosque')).strip()
        if not titulo or not autor or not categoria_libro or len(titulo)>180 or len(autor)>120 or len(categoria_libro)>90:
            raise ErrorDeLaAplicacion('Título, autor y categoría son obligatorios y deben tener longitud válida.')
        if len(descripcion)>1200: raise ErrorDeLaAplicacion('Descripción demasiado larga.')
        try: total=int(d.get('total_copies',anterior['total_copies'] if anterior else 1))
        except (ValueError,TypeError): raise ErrorDeLaAplicacion('Cantidad de ejemplares inválida.')
        if total<0 or total>100_000: raise ErrorDeLaAplicacion('La cantidad de ejemplares debe estar entre 0 y 100.000.')
        try: anio=int(d.get('year',anterior['year'] if anterior else hoy().year))
        except (ValueError,TypeError): raise ErrorDeLaAplicacion('Año inválido.')
        if anio<1450 or anio>hoy().year+1: raise ErrorDeLaAplicacion('Año inválido.')
        if color not in ['bosque','coral','mostaza','vino','azul','petroleo','terracota','lavanda','verde','crema','ciruela']:
            color='bosque'
        return (titulo,autor,categoria_libro,anio,descripcion,color,total)

    def crear_libro_administrador(self):
        t,a,c,y,d,color,total=self.revisar_libro(self.leer_datos())
        base_de_datos=self.base_de_datos()
        cursor=base_de_datos.execute('''INSERT INTO books(title,author,category,year,description,theme,total_copies,available_copies,featured,created_at)
                       VALUES(?,?,?,?,?,?,?,?,0,?)''',(t,a,c,y,d,color,total,total,fecha_actual_con_hora()))
        base_de_datos.commit()
        return self.responder_json({'ok':True,'id':cursor.lastrowid},201)

    def editar_libro_administrador(self,id_en_texto):
        try: id_libro=int(id_en_texto)
        except ValueError: raise ErrorDeLaAplicacion('Libro inválido.')
        base_de_datos=self.base_de_datos(); base_de_datos.execute('BEGIN IMMEDIATE')
        try:
            anterior=base_de_datos.execute('SELECT * FROM books WHERE id=?',(id_libro,)).fetchone()
            if not anterior: raise ErrorDeLaAplicacion('Libro no encontrado.',404)
            t,a,c,y,d,color,total=self.revisar_libro(self.leer_datos(),anterior)
            ocupados=anterior['total_copies']-anterior['available_copies']
            if total<ocupados: raise ErrorDeLaAplicacion(f'Hay {ocupados} ejemplares apartados o prestados; no puedes reducir el inventario por debajo de ese número.',409)
            base_de_datos.execute('''UPDATE books SET title=?,author=?,category=?,year=?,description=?,theme=?,total_copies=?,available_copies=? WHERE id=?''',
                       (t,a,c,y,d,color,total,total-ocupados,id_libro))
            base_de_datos.commit()
        except Exception:
            base_de_datos.rollback();raise
        return self.responder_json({'ok':True})

    def prestamos_administrador(self):
        filas=self.base_de_datos().execute('''SELECT r.*,b.title,b.author,b.theme,u.name as user_name,u.email as user_email,o.reference
            FROM reservations r JOIN books b ON b.id=r.book_id JOIN users u ON u.id=r.user_id
            JOIN orders o ON o.id=r.order_id ORDER BY r.id DESC''').fetchall()
        return self.responder_json({'reservations':[self.acomodar_datos_reserva(registro) for registro in filas]})

    def cambiar_prestamo_administrador(self,id_en_texto):
        try: id_reserva=int(id_en_texto)
        except ValueError: raise ErrorDeLaAplicacion('Reserva inválida.')
        datos=self.leer_datos(); accion=datos.get('action')
        if accion not in ('entregar','devolver','cancelar'):
            raise ErrorDeLaAplicacion('Acción inválida.')
        base_de_datos=self.base_de_datos(); base_de_datos.execute('BEGIN IMMEDIATE')
        try:
            registro=base_de_datos.execute('SELECT * FROM reservations WHERE id=?',(id_reserva,)).fetchone()
            if not registro:raise ErrorDeLaAplicacion('Reserva no encontrada.',404)
            if accion=='entregar':
                if registro['status']!='reservada':raise ErrorDeLaAplicacion('Solo se puede entregar una reserva pendiente.',409)
                base_de_datos.execute("UPDATE reservations SET status='prestada',loaned_at=?,due_at=? WHERE id=?",(fecha_actual_con_hora(),fecha_despues_de(DIAS_PRESTAMO),id_reserva))
            elif accion=='devolver':
                if registro['status']!='prestada':raise ErrorDeLaAplicacion('Solo se pueden devolver libros entregados.',409)
                base_de_datos.execute("UPDATE reservations SET status='devuelta',returned_at=? WHERE id=?",(fecha_actual_con_hora(),id_reserva))
                base_de_datos.execute('UPDATE books SET available_copies=available_copies+1 WHERE id=?',(registro['book_id'],))
            else:
                if registro['status']!='reservada':raise ErrorDeLaAplicacion('Solo se pueden cancelar reservas pendientes.',409)
                base_de_datos.execute("UPDATE reservations SET status='cancelada' WHERE id=?",(id_reserva,))
                base_de_datos.execute('UPDATE books SET available_copies=available_copies+1 WHERE id=?',(registro['book_id'],))
            base_de_datos.commit()
        except Exception:
            base_de_datos.rollback();raise
        return self.responder_json({'ok':True})

    def consultar_movimientos(self):
        return self.base_de_datos().execute('''SELECT t.id,t.reference,t.amount_cop,t.method,t.status,t.created_at,u.name,u.email,
            (SELECT COUNT(*) FROM reservations r WHERE r.order_id=t.order_id) as items
            FROM transactions t JOIN orders o ON o.id=t.order_id JOIN users u ON u.id=o.user_id
            ORDER BY t.id DESC''').fetchall()

    def ver_contabilidad(self):
        filas=[pasar_a_diccionario(registro) for registro in self.consultar_movimientos()]
        total=sum(registro['amount_cop'] for registro in filas if registro['status']=='aprobado')
        por_mes={}
        for registro in filas:
            if registro['status']=='aprobado':
                clave=registro['created_at'][:7]
                por_mes[clave]=por_mes.get(clave,0)+registro['amount_cop']
        return self.responder_json({'transactions':filas,'total_cop':total,'operations':len(filas),
                               'average_cop':round(total/len(filas)) if filas else 0,
                               'by_month':[{'month':clave,'amount':valor_aux} for clave,valor_aux in sorted(por_mes.items())][-6:]})

    def descargar_contabilidad(self):
        archivo_csv=io.StringIO()
        escritor=csv.writer(archivo_csv)
        escritor.writerow(['Referencia','Cliente','Correo','Fecha','Método','Valor COP simulado','Estado','Libros'])
        for fila in self.consultar_movimientos():
            registro=pasar_a_diccionario(fila)
            escritor.writerow([registro['reference'],registro['name'],registro['email'],registro['created_at'],registro['method'],registro['amount_cop'],registro['status'],registro['items']])
        datos=archivo_csv.getvalue().encode('utf-8-sig')
        return self.enviar_descarga(datos,'text/csv; charset=utf-8',f'contabilidad-demo-{hoy()}.csv')

    # Sacamos una copia que se puede descargar desde el panel de administración.
    def hacer_respaldo(self):
        with tempfile.TemporaryDirectory() as temporal:
            archivo_destino=Path(temporal)/'backup.sqlite3'
            base_origen=self.base_de_datos()
            base_destino=sqlite3.connect(archivo_destino)
            try:
                base_origen.backup(base_destino)
            finally:
                base_destino.close()
            return archivo_destino.read_bytes()

    def descargar_respaldo(self):
        respaldo=self.hacer_respaldo()
        return self.enviar_descarga(respaldo,'application/vnd.sqlite3',f'raices-respaldo-{hoy()}.sqlite3')

    # Probamos la copia abriéndola aparte, sin modificar los datos que se usan.
    def verificar_respaldo(self):
        contenido=self.hacer_respaldo()
        with tempfile.TemporaryDirectory() as carpeta:
            archivo_recuperado=Path(carpeta)/'restaurado.sqlite3'
            archivo_recuperado.write_bytes(contenido)
            with abrir_bd(archivo_recuperado) as base_restaurada:
                integridad=base_restaurada.execute('PRAGMA integrity_check').fetchone()[0]
                conteos={clave:base_restaurada.execute(f'SELECT COUNT(*) FROM {clave}').fetchone()[0]
                        for clave in ('books','users','orders','reservations','transactions')}
            if integridad!='ok':raise ErrorDeLaAplicacion('La verificación de integridad del respaldo falló.',500)
        return self.responder_json({'ok':True,'message':'Respaldo generado, recuperado en una base temporal y verificado correctamente.',
                               'integrity':integridad,'tables':conteos,'backup_bytes':len(contenido),'verified_at':fecha_actual_con_hora()})

    def do_GET(self): self.manejar_solicitud('GET')
    def do_POST(self): self.manejar_solicitud('POST')
    def do_PATCH(self): self.manejar_solicitud('PATCH')
    def do_DELETE(self): self.manejar_solicitud('DELETE')

    def manejar_solicitud(self,metodo):
        try:
            if urlparse(self.path).path.startswith('/api/'):
                liberar_reservas_vencidas(self.base_de_datos())
            self.atender_ruta(metodo)
        except ErrorDeLaAplicacion as exc:
            self.responder_json({'error':exc.mensaje},exc.estado)
        except sqlite3.Error as exc:
            print('SQLite error:', repr(exc))
            self.responder_json({'error':'Se produjo un error de base de datos.'},500)
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception as exc:
            print('Server error:', repr(exc))
            self.responder_json({'error':'Error interno del prototipo.'},500)


def iniciar_programa():
    direccion=os.environ.get('RAICES_HOST','127.0.0.1')
    puerto=int(os.environ.get('RAICES_PORT','5000'))
    ruta_bd=Path(os.environ.get('RAICES_DB',str(ARCHIVO_BD)))
    servidor=ServidorBiblioteca((direccion,puerto),ManejadorBiblioteca,ruta_bd=ruta_bd)
    print(f'\n  Biblioteca Raíces · Prototipo académico')
    print(f'  Abre en el navegador: http://{direccion}:{servidor.server_port}')
    print(f'  Administración demo: admin@raices.local / AdminDemo2026!')
    print(f'  Lector demo: lector@raices.local / LectorDemo2026!')
    print('  CTRL+C para detener. Los pagos y el inventario inicial son simulados.\n')
    try: servidor.serve_forever()
    except KeyboardInterrupt: pass
    finally: servidor.server_close()

if __name__=='__main__': iniciar_programa()
