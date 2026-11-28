"""Pruebas básicas del proyecto. Revisan varias tareas desde el servidor.
Para ejecutarlas: python -m unittest discover -s tests -v
"""
import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from servidor import ServidorBiblioteca, ManejadorBiblioteca, hoy


class ClientePruebas:
    def __init__(self, puerto):
        self.puerto=puerto
        self.cookie_sesion=''
        self.token_seguridad=''

    def pedir(self, metodo, ruta, cuerpo=None):
        encabezados={}
        if self.cookie_sesion:encabezados['Cookie']=self.cookie_sesion
        if metodo != 'GET':
            encabezados['Content-Type']='application/json'
            encabezados['X-CSRF-Token']=self.token_seguridad
        contenido=json.dumps(cuerpo if cuerpo is not None else {}).encode('utf-8') if metodo != 'GET' else None
        conexion=http.client.HTTPConnection('127.0.0.1',self.puerto,timeout=10)
        conexion.request(metodo,ruta,body=contenido,headers=encabezados)
        respuesta=conexion.getresponse()
        datos=respuesta.read()
        cookie_recibida=respuesta.getheader('Set-Cookie')
        if cookie_recibida:
            self.cookie_sesion=cookie_recibida.split(';')[0]
        codigo_http=respuesta.status
        tipo_contenido=respuesta.getheader('Content-Type','')
        conexion.close()
        if 'application/json' in tipo_contenido:
            datos_respuesta=json.loads(datos)
            if datos_respuesta.get('csrf'):self.token_seguridad=datos_respuesta['csrf']
        else:datos_respuesta=datos
        return codigo_http,datos_respuesta

    def iniciar(self):
        codigo_http,datos=self.pedir('GET','/api/session')
        assert codigo_http==200
        return datos

    def entrar(self,correo,clave):
        codigo_http,datos=self.pedir('POST','/api/login',{'email':correo,'password':clave})
        assert codigo_http==200, datos
        return datos


class PruebasBiblioteca(unittest.TestCase):
    def setUp(self):
        self.carpeta_temporal=tempfile.TemporaryDirectory()
        self.ruta_bd=Path(self.carpeta_temporal.name)/'test.sqlite3'
        self.servidor=ServidorBiblioteca(('127.0.0.1',0),ManejadorBiblioteca,ruta_bd=self.ruta_bd)
        self.hilo=threading.Thread(target=self.servidor.serve_forever,daemon=True)
        self.hilo.start()
        self.visitante=ClientePruebas(self.servidor.server_port)
        self.lector=ClientePruebas(self.servidor.server_port)
        self.administrador=ClientePruebas(self.servidor.server_port)
        self.visitante.iniciar();self.lector.iniciar();self.administrador.iniciar()

    def tearDown(self):
        self.servidor.shutdown();self.servidor.server_close();self.hilo.join(timeout=5)
        self.carpeta_temporal.cleanup()

    def entrar_lector(self):return self.lector.entrar('lector@raices.local','LectorDemo2026!')
    def entrar_administrador(self):return self.administrador.entrar('admin@raices.local','AdminDemo2026!')

    def test_01_catalogo_publico_y_permisos(self):
        codigo,datos_obtenidos=self.visitante.pedir('GET','/api/catalog')
        self.assertEqual(codigo,200)
        self.assertEqual(len(datos_obtenidos['books']),18)
        self.assertTrue(any(b['title']=='Cien años de soledad' and b['author']=='Gabriel García Márquez' for b in datos_obtenidos['books']))
        self.assertGreaterEqual(len(datos_obtenidos['categories']),5)
        codigo,_=self.visitante.pedir('GET','/api/admin/accounting')
        self.assertEqual(codigo,401)
        codigo,_=self.visitante.pedir('GET','/api/cart')
        self.assertEqual(codigo,401)
        codigo,_=self.visitante.pedir('POST','/api/cart',{'book_id':1})
        self.assertEqual(codigo,401)
        self.entrar_lector()
        codigo,_=self.lector.pedir('GET','/api/admin/users')
        self.assertEqual(codigo,403)
        codigo,_=self.lector.pedir('GET','/api/admin/backup')
        self.assertEqual(codigo,403)

    def test_02_registro_de_lectores(self):
        codigo,datos_obtenidos=self.visitante.pedir('POST','/api/register',{'name':'Mariana Pérez','email':'mariana@example.test','password':'ClaveSegura123!'})
        self.assertEqual(codigo,201)
        self.assertEqual(datos_obtenidos['user']['role'],'lector')
        self.assertEqual(datos_obtenidos['user']['name'],'Mariana Pérez')
        codigo,datos_obtenidos=self.visitante.pedir('GET','/api/cart')
        self.assertEqual(codigo,200)
        codigo,datos_obtenidos=self.visitante.pedir('POST','/api/logout')
        self.assertEqual(codigo,200)
        self.visitante.iniciar()
        codigo,datos_obtenidos=self.visitante.pedir('POST','/api/login',{'email':'mariana@example.test','password':'ClaveSegura123!'})
        self.assertEqual(codigo,200)
        self.assertEqual(datos_obtenidos['user']['role'],'lector')
        codigo,datos_obtenidos=self.visitante.pedir('POST','/api/register',{'name':'Otro','email':'mariana@example.test','password':'ClaveSegura123!'})
        self.assertEqual(codigo,409)

    def test_03_carrito_pago_y_contabilidad(self):
        self.entrar_lector();self.entrar_administrador()
        codigo,datos_obtenidos=self.lector.pedir('POST','/api/cart',{'book_id':1})
        self.assertEqual(codigo,200)
        self.assertEqual(len(datos_obtenidos['items']),1)
        codigo,fallo=self.lector.pedir('POST','/api/checkout',{'method':'pse_demo','simulate_failure':True})
        self.assertEqual(codigo,402)
        codigo,datos_obtenidos=self.lector.pedir('GET','/api/cart')
        self.assertEqual(len(datos_obtenidos['items']),1)
        codigo,confirmacion=self.lector.pedir('POST','/api/checkout',{'method':'pse_demo'})
        self.assertEqual(codigo,201)
        self.assertEqual(confirmacion['amount_cop'],3000)
        self.assertEqual(len(confirmacion['books']),1)
        codigo,datos_obtenidos=self.lector.pedir('GET','/api/my/reservations')
        self.assertEqual(len(datos_obtenidos['reservations']),1)
        self.assertEqual(datos_obtenidos['reservations'][0]['status'],'reservada')
        codigo,catalogo=self.visitante.pedir('GET','/api/catalog')
        self.assertEqual(catalogo['books'][0]['available_copies'],4)
        codigo,contabilidad=self.administrador.pedir('GET','/api/admin/accounting')
        self.assertEqual(contabilidad['total_cop'],3000)
        self.assertEqual(contabilidad['operations'],1)
        self.assertEqual(contabilidad['transactions'][0]['reference'],confirmacion['reference'])
        codigo,contenido=self.administrador.pedir('GET','/api/admin/accounting/export')
        self.assertEqual(codigo,200)
        self.assertTrue(contenido.startswith(b'\xef\xbb\xbf'))

    def test_04_entrega_devolucion_y_existencias(self):
        self.entrar_lector();self.entrar_administrador()
        self.lector.pedir('POST','/api/cart',{'book_id':2})
        self.lector.pedir('POST','/api/checkout',{'method':'tarjeta_demo'})
        codigo,respuesta=self.administrador.pedir('GET','/api/admin/reservations')
        id_reserva=respuesta['reservations'][0]['id']
        codigo,respuesta=self.administrador.pedir('PATCH',f'/api/admin/reservations/{id_reserva}',{'action':'entregar'})
        self.assertEqual(codigo,200)
        codigo,respuesta=self.lector.pedir('GET','/api/my/reservations')
        self.assertEqual(respuesta['reservations'][0]['due_at'],(hoy()+timedelta(days=7)).isoformat())
        self.assertEqual(respuesta['reservations'][0]['status'],'prestada')
        codigo,respuesta=self.administrador.pedir('PATCH',f'/api/admin/reservations/{id_reserva}',{'action':'devolver'})
        self.assertEqual(codigo,200)
        codigo,catalogo=self.visitante.pedir('GET','/api/catalog')
        self.assertEqual(next(b for b in catalogo['books'] if b['id']==2)['available_copies'],4)

    def test_05_cancelar_reserva(self):
        self.entrar_lector()
        self.lector.pedir('POST','/api/cart',{'book_id':3})
        self.lector.pedir('POST','/api/checkout',{'method':'pse_demo'})
        _,datos_obtenidos=self.lector.pedir('GET','/api/my/reservations')
        id_reserva=datos_obtenidos['reservations'][0]['id']
        codigo,_=self.lector.pedir('POST',f'/api/my/reservations/{id_reserva}/cancel')
        self.assertEqual(codigo,200)
        _,datos_obtenidos=self.visitante.pedir('GET','/api/catalog')
        self.assertEqual(next(b for b in datos_obtenidos['books'] if b['id']==3)['available_copies'],3)

    def test_06_limite_y_prestamos_vencidos(self):
        self.entrar_lector();self.entrar_administrador()
        for id_libro in [1,2,3]:
            codigo,_=self.lector.pedir('POST','/api/cart',{'book_id':id_libro})
            self.assertEqual(codigo,200)
        codigo,_=self.lector.pedir('POST','/api/cart',{'book_id':4})
        self.assertEqual(codigo,409)
        codigo,_=self.lector.pedir('POST','/api/checkout',{'method':'efectivo_demo'})
        self.assertEqual(codigo,201)
        codigo,_=self.lector.pedir('POST','/api/cart',{'book_id':4})
        self.assertEqual(codigo,200)  # Carrito acepta, pero checkout valida el límite global.
        codigo,datos_obtenidos=self.lector.pedir('POST','/api/checkout',{'method':'pse_demo'})
        self.assertEqual(codigo,409)
        _,administrador=self.administrador.pedir('GET','/api/admin/reservations')
        id_reserva=administrador['reservations'][0]['id']
        self.administrador.pedir('PATCH',f'/api/admin/reservations/{id_reserva}',{'action':'entregar'})
        with sqlite3.connect(self.ruta_bd) as base_de_datos:
            base_de_datos.execute('UPDATE reservations SET due_at=? WHERE id=?',((hoy()-timedelta(days=3)).isoformat(),id_reserva))
            base_de_datos.commit()
        _,datos_obtenidos=self.lector.pedir('GET','/api/my/reservations')
        self.assertTrue(any(registro['display_status']=='vencida' for registro in datos_obtenidos['reservations']))
        self.assertEqual(self.lector.pedir('POST','/api/checkout',{'method':'pse_demo'})[0],409)

    def test_07_suspender_y_activar_lectores(self):
        self.entrar_lector();self.entrar_administrador()
        codigo,datos_obtenidos=self.administrador.pedir('GET','/api/admin/users')
        id_usuario=next(usuario['id'] for usuario in datos_obtenidos['users'] if usuario['email']=='lector@raices.local')
        id_administrador=next(usuario['id'] for usuario in datos_obtenidos['users'] if usuario['email']=='admin@raices.local')
        self.assertEqual(self.administrador.pedir('PATCH',f'/api/admin/users/{id_administrador}',{'active':False})[0],409)
        self.assertEqual(self.administrador.pedir('PATCH',f'/api/admin/users/{id_usuario}',{'active':False})[0],200)
        self.assertEqual(self.lector.pedir('GET','/api/cart')[0],401)
        self.assertEqual(self.administrador.pedir('PATCH',f'/api/admin/users/{id_usuario}',{'active':True})[0],200)

    def test_08_respaldo_y_recuperacion(self):
        self.entrar_administrador()
        codigo,result=self.administrador.pedir('POST','/api/admin/backup/verify')
        self.assertEqual(codigo,200)
        self.assertEqual(result['integrity'],'ok')
        self.assertEqual(result['tables']['books'],18)
        codigo,archivo_bytes=self.administrador.pedir('GET','/api/admin/backup')
        self.assertEqual(codigo,200)
        self.assertTrue(archivo_bytes.startswith(b'SQLite format 3'))
        respaldo_guardado=Path(self.carpeta_temporal.name)/'recovered.sqlite3'
        respaldo_guardado.write_bytes(archivo_bytes)
        with sqlite3.connect(respaldo_guardado) as base_de_datos:
            self.assertEqual(base_de_datos.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(base_de_datos.execute('SELECT COUNT(*) FROM books').fetchone()[0],18)
            self.assertEqual(base_de_datos.execute('SELECT COUNT(*) FROM users').fetchone()[0],2)

    def test_09_reserva_no_recogida(self):
        self.entrar_lector()
        self.lector.pedir('POST','/api/cart',{'book_id':1})
        self.lector.pedir('POST','/api/checkout',{'method':'pse_demo'})
        with sqlite3.connect(self.ruta_bd) as base_de_datos:
            base_de_datos.execute("UPDATE reservations SET pickup_deadline=?",((hoy()-timedelta(days=1)).isoformat(),))
            base_de_datos.commit()
        _,catalogo=self.visitante.pedir('GET','/api/catalog')
        self.assertEqual(next(b for b in catalogo['books'] if b['id']==1)['available_copies'],5)
        _,reservas=self.lector.pedir('GET','/api/my/reservations')
        self.assertEqual(reservas['reservations'][0]['status'],'expirada')

    def test_10_existencias_y_acceso_protegido(self):
        self.entrar_lector();self.entrar_administrador()
        self.lector.pedir('POST','/api/cart',{'book_id':1})
        self.lector.pedir('POST','/api/checkout',{'method':'pse_demo'})
        codigo,datos_obtenidos=self.administrador.pedir('PATCH','/api/admin/books/1',{'total_copies':0})
        self.assertEqual(codigo,409)
        codigo,datos_obtenidos=self.administrador.pedir('PATCH','/api/admin/books/1',{'total_copies':1})
        self.assertEqual(codigo,200)
        _,catalogo=self.visitante.pedir('GET','/api/catalog')
        self.assertEqual(catalogo['books'][0]['available_copies'],0)
        otro_cliente=ClientePruebas(self.servidor.server_port)
        otro_cliente.iniciar()
        otro_cliente.token_seguridad='incorrect-token'
        self.assertEqual(otro_cliente.pedir('POST','/api/register',{'name':'Test','email':'t@test.com','password':'12345678'})[0],403)


if __name__=='__main__':unittest.main(verbosity=2)
