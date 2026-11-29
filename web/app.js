'use strict';

/* Aquí está lo que se ve en la página y lo que pasa cuando alguien toca
   un botón. El servidor guarda los cambios en la base de datos. */
const estado = {
  usuario: null, tokenSeguridad: '', tarifa: 3000, libros: [], categorias: [], carrito: [],
  pantalla: 'home', pestanaAdmin: 'overview', datosAdmin: {},
  busqueda: '', categoria: 'Todos', orden: 'destacados',soloDisponibles: false,
  carritoAbierto: false, ventana: null, libroPendiente: null,misPrestamos: [],filtroPrestamos: 'todos',
  menuMovil: false, resultadoRespaldo: null,
};
const buscarElemento = (selector, raiz=document) => raiz.querySelector(selector);
const buscarElementos = (selector, raiz=document) => [...raiz.querySelectorAll(selector)];
const escaparTexto = (texto) => String(texto ?? '').replace(/[&<>"']/g, caracter => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[caracter]));
const icono = (nombre, tamano='') => `<svg class="ico ${tamano}" aria-hidden="true"><use href="#i-${nombre}"/></svg>`;
const formatoPesos = (numero) => new Intl.NumberFormat('es-CO',{style:'currency',currency:'COP',maximumFractionDigits:0}).format(Number(numero)||0);
const formatoFecha = (datos) => !datos ? '—' : new Date(String(datos).substring(0,10)+'T12:00:00').toLocaleDateString('es-CO',{day:'numeric',month:'short',year:'numeric'});
const formatoFechaHora = (datos) => !datos ? '—' : String(datos).replace('T',' ').slice(0,16);
const nombresEstado = {'reservada':'Reservada','prestada':'En préstamo','vencida':'Vencida','devuelta':'Devuelta','cancelada':'Cancelada','expirada':'Expirada','aprobado':'Aprobado'};
const nombresPago = {'pse_demo':'PSE demo','tarjeta_demo':'Tarjeta demo','efectivo_demo':'Efectivo demo'};
const iconosCategoria = {'Clásicos':'✦','Realismo mágico':'◉','Novela contemporánea':'❋','Memoria':'✧','Narrativa urbana':'⌘','Cuentos':'❝'};

async function pedirAlServidor(ruta,{method: metodo='GET',body: contenido}={}) {
  const opciones = {method: metodo, credentials:'same-origin', headers:{'Accept':'application/json'}};
  if(metodo !== 'GET') {
    opciones.headers['X-CSRF-Token']=estado.tokenSeguridad;
    opciones.headers['Content-Type']='application/json';
    opciones.body=JSON.stringify(contenido || {});
  }
  const respuesta=await fetch(ruta,opciones);
  const datos=await respuesta.json().catch(()=>({error:'No fue posible leer la respuesta del servidor.'}));
  if(!respuesta.ok) throw Object.assign(new Error(datos.error || 'No fue posible completar la solicitud.'),{status:respuesta.status});
  return datos;
}
function avisar(mensaje,tipo='success') {
  const zonaAvisos=buscarElemento('#toasts'); if(!zonaAvisos)return;
  const cuadro=document.createElement('div');cuadro.className=`toast ${tipo==='error'?'error':''}`;cuadro.textContent=mensaje;
  zonaAvisos.appendChild(cuadro);setTimeout(()=>cuadro.remove(),4700);
}
function mostrarError(error){console.error(error);avisar(error?.message||'Se produjo un error inesperado.','error');}
async function cargarCatalogo(){const datos=await pedirAlServidor('/api/catalog');estado.libros=datos.books;estado.categorias=datos.categories;}
async function cargarCarrito(){if(!estado.usuario){estado.carrito=[];return;}const datos=await pedirAlServidor('/api/cart');estado.carrito=datos.items;}
function actualizarMenu(){
  const tieneSesion=Boolean(estado.usuario),esAdmin=estado.usuario?.role==='admin';
  buscarElemento('#myNav').hidden=!tieneSesion;
  buscarElemento('#adminNav').hidden=!esAdmin;
  buscarElemento('#userButtonText').textContent=tieneSesion?(estado.usuario.name.split(' ')[0]):'Ingresar';
  buscarElemento('.signin-btn').setAttribute('aria-label',tieneSesion?`Cuenta de ${estado.usuario.name}`:'Ingresar o registrarse');
  const contador=buscarElemento('#bagCount');contador.textContent=estado.carrito.length;contador.hidden=estado.carrito.length===0;
  buscarElementos('.nav-link').forEach(numero=>numero.classList.toggle('is-active',numero.dataset.nav===estado.pantalla));
}
function irA(pantalla){
  if(pantalla==='my' && !estado.usuario){abrirRegistro('login');return;}
  if(pantalla==='admin' && estado.usuario?.role!=='admin'){avisar('Esta sección es solo para administración.','error');return;}
  estado.pantalla=pantalla;
  estado.menuMovil=false;buscarElemento('#mainNav').classList.remove('open');
  if(location.hash!==`#${pantalla}`)history.pushState({pantalla},'',`#${pantalla}`);
  actualizarMenu();mostrarPantalla();window.scrollTo({top:0,behavior:'smooth'});
  if(pantalla==='my')actualizarMisPrestamos();
  if(pantalla==='admin')actualizarAdministracion();
}
function quitarTildes(texto){return String(texto||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();}
function filtrarLibros(librosOrigen=estado.libros){
  let lista=[...librosOrigen];
  if (estado.soloDisponibles) {
    lista = lista.filter(libro => libro.available_copies > 0);
  }
  if(estado.categoria!=='Todos')lista=lista.filter(libro=>libro.category===estado.categoria);
  if(estado.busqueda.trim()){const busquedaTexto=quitarTildes(estado.busqueda.trim());lista=lista.filter(libro=>quitarTildes(`${libro.title} ${libro.author} ${libro.category}`).includes(busquedaTexto));}
  if(estado.orden==='titulo')lista.sort((primero,libro)=>primero.title.localeCompare(libro.title,'es'));
  if (estado.orden === 'autor') {
    lista.sort((primero, libro) =>
      primero.author.localeCompare(libro.author, 'es', {
        sensitivity: 'base'
      }) || primero.title.localeCompare(libro.title, 'es')
    );
  }
  if(estado.orden==='recientes')lista.sort((primero,libro)=>(libro.year||0)-(primero.year||0));
  if(estado.orden==='disponibles')lista.sort((primero,libro)=>(libro.available_copies>0)-(primero.available_copies>0) || (libro.featured-primero.featured));
  return lista;
}
function portadaLibro(libro,clase='book-cover'){
  return `<div class="${clase} cover-${escaparTexto(libro.theme||'bosque')}">
    <span class="cover-top">biblioteca raíces</span><div><div class="cover-title">${escaparTexto(libro.title)}</div><div class="cover-line"></div></div>
    <span class="cover-author">${escaparTexto(libro.author)}</span></div>`;
}
function tarjetaLibro(libro){const agotado=libro.available_copies<=0;return `<article class="book-card">
  <div class="book-art-wrap"><span class="book-tag ${agotado?'out':''}">${agotado?'Agotado':libro.featured?'Recomendado':'Lectura disponible'}</span>${portadaLibro(libro)}</div>
  <div class="book-info"><div class="book-category">${escaparTexto(libro.category)} · ${escaparTexto(libro.year)}</div>
   <h3 class="book-title">${escaparTexto(libro.title)}</h3><p class="book-author">${escaparTexto(libro.author)}</p>
   <div class="book-bottom"><span class="book-availability ${agotado?'is-out':''}">${agotado?'Sin ejemplares':`${libro.available_copies} disponible${libro.available_copies!==1?'s':''}`}</span>
    <button class="book-button" data-action="book-add" data-book-id="${libro.id}" ${agotado?'disabled':''}>${icono('bag','small')} Apartar</button></div>
   <button class="text-link" data-action="book-detail" data-book-id="${libro.id}" style="font-size:11px;padding:9px 0 0">Ver detalles ${icono('arrow','small')}</button>
  </div></article>`;}
function mensajeVacio(titulo,mensaje,textoBoton='',accion='catalog'){
  return `<div class="empty-state"><div class="empty-icon">${icono('book')}</div><h3>${escaparTexto(titulo)}</h3><p>${escaparTexto(mensaje)}</p>${textoBoton?`<button class="btn btn-primary" data-nav="${escaparTexto(accion)}">${escaparTexto(textoBoton)} ${icono('arrow','small')}</button>`:''}</div>`;
}
function mostrarInicio(){
  const principales=estado.libros.slice(0,3);
  return `<section class="hero"><div class="container hero-inner">
   <div class="hero-copy"><div class="eyebrow">Catálogo de libros colombianos</div>
    <h1 class="hero-title">Biblioteca<br><em>Raíces.</em></h1>
    <p class="hero-subtitle">Consulta libros de autores colombianos, revisa si están disponibles y aparta los que quieras leer. Puedes mirar el catálogo sin registrarte.</p>
    <div class="hero-actions"><button class="btn btn-primary" data-nav="catalog">Explorar libros ${icono('arrow','small')}</button><button class="btn btn-outline" data-nav="about">¿Cómo funciona? ${icono('arrowup','small')}</button></div>
    <div class="hero-extras"><span class="hero-extra">${icono('check','small')} Catálogo abierto a todos</span><span class="hero-extra">${icono('check','small')} Reservas en línea</span></div>
   </div><div class="hero-display"><div class="hero-orbit"></div>
    ${principales.map((libro,indice)=>`<div class="hero-book hero-book-${indice+1} cover-${escaparTexto(libro.theme)}">${portadaLibro(libro,'book-cover').replace('class="book-cover','class="book-cover hero-cover')}</div>`).join('')}
    <div class="hero-small-note"><span>✦</span><div><strong>Historias de Colombia</strong><small>Leemos nuestras raíces</small></div></div>
   </div>
  </div></section>
  <section class="section compact"><div class="container"><div class="section-header"><div><div class="kicker">Explora nuestra colección</div><h2 class="section-title">Explora por categorías</h2><p class="section-text">Cada historia tiene un camino distinto. Encuentra el tuyo.</p></div><button class="text-link" data-nav="catalog">Ver todo el catálogo ${icono('arrow','small')}</button></div>
   <div class="category-grid">${estado.categorias.map((categoria,indice)=>`<button class="category-card" data-category="${escaparTexto(categoria.category)}"><span class="category-icon">${iconosCategoria[categoria.category]||'✿'}</span><span><strong>${escaparTexto(categoria.category)}</strong><small>${categoria.total} ${categoria.total===1?'libro':'libros'}</small></span></button>`).join('')}</div></div></section>
  <section class="section tint"><div class="container"><div class="section-header"><div><div class="kicker">Selección de nuestra biblioteca</div><h2 class="section-title">Libros recomendados</h2><p class="section-text">Estos son algunos de los títulos que tenemos en el catálogo.</p></div><button class="text-link" data-nav="catalog">Explorar todos ${icono('arrow','small')}</button></div>
   <div class="books-grid">${estado.libros.filter(elemento=>elemento.featured).slice(0,8).map(tarjetaLibro).join('')}</div></div></section>
  <section class="section"><div class="container"><div class="section-header"><div><div class="kicker">Tu biblioteca, sin complicaciones</div><h2 class="section-title">Así de sencillo es leer más</h2></div></div>
  <div class="feature-strip"><div class="feature"><div class="feature-icon">${icono('search')}</div><div><h3>Descubre</h3><p>Explora nuestros libros por título, autor o género sin necesidad de registrarte.</p></div></div>
  <div class="feature"><div class="feature-icon">${icono('bag')}</div><div><h3>Aparta</h3><p>Crea una cuenta sencilla, guarda hasta tres títulos y confirma tu reserva.</p></div></div>
  <div class="feature"><div class="feature-icon">${icono('calendar')}</div><div><h3>Disfruta</h3><p>Recoge tus libros dentro de tres días y léelos durante siete días desde su entrega.</p></div></div></div>
  <div class="quote-banner"><div><h2>Busca el libro que quieras leer.</h2><p>En el catálogo encontrarás clásicos, novelas y cuentos de autores colombianos.</p></div><button class="btn" data-nav="catalog">Encuentra tu próxima historia ${icono('arrow','small')}</button></div>
  </div></section>`;
}
function botonesCategorias(){return `<div class="filter-row">${['Todos',...estado.categorias.map(categoria=>categoria.category)].map(categoria=>`<button class="filter-chip ${estado.categoria===categoria?'active':''}" data-catalog-filter="${escaparTexto(categoria)}">${escaparTexto(categoria)}</button>`).join('')}</div>`;}
function mostrarCatalogo(){
 return `<section class="catalog-hero"><div class="container"><div class="eyebrow">Descubre nuestras estanterías</div><h1>Encuentra tu próxima <em>lectura.</em></h1><p>Autores colombianos, historias para viajar sin salir de casa.</p></div></section>
 <section class="section compact"><div class="container"><div class="catalog-controls"><label class="search-field">${icono('search')}<input id="catalogSearch" type="search" autocomplete="off" placeholder="Busca por libro, autor o categoría…" aria-label="Buscar en el catálogo" value="${escaparTexto(estado.busqueda)}"></label>
<select class="select-field" id="catalogSort" aria-label="Ordenar libros">
  <option value="destacados" ${estado.orden==='destacados'?'selected':''}>Destacados</option>
  <option value="titulo" ${estado.orden==='titulo'?'selected':''}>Título A–Z</option>
  <option value="autor" ${estado.orden==='autor'?'selected':''}>Autor A–Z</option>
  <option value="recientes" ${estado.orden==='recientes'?'selected':''}>Más recientes</option>
  <option value="disponibles" ${estado.orden==='disponibles'?'selected':''}>Disponibles primero</option>
</select>
</div>

<label style="display:flex;align-items:center;gap:8px;margin:16px 0;">
  <input type="checkbox" id="onlyAvailable"
    ${estado.soloDisponibles ? 'checked' : ''}>
  Solo libros disponibles
</label>

<button type="button"
  id="resetCatalogFilters"
  class="btn btn-outline btn-sm"
  style="margin-bottom:16px;">
  Limpiar filtros
</button>
  <div id="catalogChips">${botonesCategorias()}</div><div class="catalog-stat" id="catalogCount"></div><div class="books-grid" id="catalogGrid"></div>
  <div class="notice" style="margin-top:55px">${icono('info')} Los títulos y autores son obras reales de Colombia. Los ejemplares, su disponibilidad y los cargos mostrados son datos ficticios usados exclusivamente en este prototipo académico.</div>
  </div></section>`;
}
function restablecerFiltrosCatalogo() {
  estado.busqueda = '';
  estado.categoria = 'Todos';
  estado.orden = 'destacados';
  estado.soloDisponibles = false;

  const buscador = document.getElementById('catalogSearch');
  const orden = document.getElementById('catalogSort');
  const disponibles = document.getElementById('onlyAvailable');

  if (buscador) {
    buscador.value = '';
  }

  if (orden) {
    orden.value = 'destacados';
  }

  if (disponibles) {
    disponibles.checked = false;
  }

  actualizarLibros();
}
// Actualizamos las tarjetas cuando cambian la búsqueda o la categoría.
function actualizarLibros(){
 if(!buscarElemento('#catalogGrid'))return;
 const filtrados=filtrarLibros();
 buscarElemento('#catalogGrid').innerHTML=filtrados.length?filtrados.map(tarjetaLibro).join(''):mensajeVacio('No encontramos libros','Prueba otra búsqueda o selecciona una categoría diferente.');
 buscarElemento('#catalogCount').textContent=`Mostrando ${filtrados.length} de ${estado.libros.length} libros`;
 buscarElemento('#catalogChips').innerHTML=botonesCategorias();
}
function mostrarComoFunciona(){return `<section class="page-hero"><div class="container"><div class="eyebrow">Queremos que disfrutes la lectura</div><h1>Tu biblioteca, <em>a tu ritmo.</em></h1><p>Reserva libros de autores colombianos siguiendo estos pasos.</p></div></section>
 <section class="page-panel"><div class="container"><div class="steps-grid">
  <article class="step-card"><div class="step-index">01</div><h3>Explora sin registrarte</h3><p>Descubre autores, consulta categorías y revisa la disponibilidad de cada libro sin crear una cuenta.</p></article>
  <article class="step-card"><div class="step-index">02</div><h3>Crea tu cuenta</h3><p>Cuando encuentres un libro para apartar, regístrate con tu nombre, correo electrónico y contraseña.</p></article>
  <article class="step-card"><div class="step-index">03</div><h3>Arma tu carrito</h3><p>Elige hasta tres libros y confirma su disponibilidad. Las reservas se guardan en tu cuenta.</p></article>
  <article class="step-card"><div class="step-index">04</div><h3>Simula tu pago</h3><p>Selecciona un método de demostración. No ingresas números de tarjeta ni se cobra dinero real.</p></article>
  <article class="step-card"><div class="step-index">05</div><h3>Recoge tus libros</h3><p>El prototipo conserva tu reserva durante tres días. La administración marca el libro como entregado.</p></article>
  <article class="step-card"><div class="step-index">06</div><h3>Lee y devuelve</h3><p>El préstamo dura siete días desde la entrega. La devolución actualiza el inventario automáticamente.</p></article>
 </div><div class="notice warn" style="margin-top:28px">${icono('info')} Las reglas de préstamo y las tarifas son supuestos para la actividad académica. Esta biblioteca es un caso simulado y no representa una institución ni ofrece pagos reales.</div>
 <div class="quote-banner"><div><h2>¿Listo para elegir tu próxima lectura?</h2><p>Tenemos historias para todos los gustos, desde clásicos hasta narrativa contemporánea.</p></div><button class="btn" data-nav="catalog">Ver catálogo ${icono('arrow','small')}</button></div>
 </div></section>`;}

function mostrarMisPrestamos() {
  const opciones = [
    ['todos', 'Todos los estados'],
    ['reservada', 'Reservadas'],
    ['prestada', 'En préstamo'],
    ['vencida', 'Vencidas'],
    ['devuelta', 'Devueltas'],
    ['cancelada', 'Canceladas'],
    ['expirada', 'Expiradas']
  ];

  return `
    <section class="page-hero compact">
      <div class="container">
        <div class="eyebrow">Tu rincón de lectura</div>
        <h1>Mis <em>préstamos.</em></h1>
        <p>Consulta tus reservas, fechas y movimientos recientes.</p>
      </div>
    </section>

    <section class="page-panel">
      <div class="container">

        <div style="margin-bottom:24px;">
          <label for="loanStatusFilter">
            Filtrar por estado:
          </label>

          <select id="loanStatusFilter" class="select-field">
            ${opciones.map(([valor, nombre]) => `
              <option value="${valor}"
                ${estado.filtroPrestamos === valor ? 'selected' : ''}>
                ${nombre}
              </option>
            `).join('')}
          </select>
        </div>

        <div id="myReservations">
          ${contenidoMisPrestamos()}
        </div>

      </div>
    </section>`;
}

function contenidoMisPrestamos(){
const prestamosFiltrados = estado.misPrestamos.filter(registro =>
  estado.filtroPrestamos === 'todos' ||
  registro.display_status === estado.filtroPrestamos
);

if (estado.misPrestamos.length && !prestamosFiltrados.length) {
  return mensajeVacio(
    'No se encontraron préstamos',
    'No tienes registros con el estado seleccionado.'
  );
}
 if(!estado.misPrestamos.length)return mensajeVacio('Aún no tienes reservas','Cuando apartes un libro, su seguimiento aparecerá aquí.','Explorar libros');
 return `<div class="reservation-grid">${prestamosFiltrados.map(registro=>`<article class="reservation-card">
  <div class="myhead"><span class="status ${escaparTexto(registro.display_status)}">${nombresEstado[registro.display_status]||escaparTexto(registro.display_status)}</span><small style="color:#93a197;font-size:10px">${escaparTexto(registro.reference)}</small></div>
  <div class="reservation-head"><div class="mini-cover cover-${escaparTexto(registro.theme)}">${escaparTexto(registro.title)}</div><div><h3>${escaparTexto(registro.title)}</h3><p>${escaparTexto(registro.author)}</p></div></div>
  <div class="reservation-meta"><div><small>Reservado el</small><strong>${formatoFecha(registro.reserved_at)}</strong></div><div><small>${registro.status==='reservada'?'Recoger antes de':'Devolver antes de'}</small><strong>${formatoFecha(registro.status==='reservada'?registro.pickup_deadline:registro.due_at)}</strong></div></div>
  ${registro.overdue?`<div class="notice warn" style="margin-top:18px">${icono('info')} Este préstamo está vencido. Devuelve el libro antes de realizar nuevas reservas.</div>`:''}
  ${registro.status==='reservada'?`<button class="btn btn-sm btn-outline" style="margin-top:19px" data-action="cancel-reservation" data-reservation-id="${registro.id}">Cancelar reserva</button>`:''}
 </article>`).join('')}</div>`;
}

async function actualizarMisPrestamos(){
 if(!estado.usuario)return;
 try{const datos=await pedirAlServidor('/api/my/reservations');estado.misPrestamos=datos.reservations;if(estado.pantalla==='my')buscarElemento('#myReservations').innerHTML=contenidoMisPrestamos();}
 catch(err){mostrarError(err);}
}
const PESTANAS_ADMIN=[['overview','grid','Resumen'],['books','book','Libros'],['loans','calendar','Préstamos'],['users','users','Usuarios'],['accounting','receipt','Contabilidad'],['backup','download','Respaldos']];
function mostrarAdministracion(){
 return `<div class="container admin-wrap"><aside class="admin-sidebar"><div class="sidebar-tag">Panel administrativo</div>${PESTANAS_ADMIN.map(([k,i,n])=>`<button class="sidebar-link ${estado.pestanaAdmin===k?'active':''}" data-admin-tab="${k}">${icono(i)} ${n}</button>`).join('')}</aside>
 <div class="admin-content"><div class="admin-top"><div><div class="eyebrow">Biblioteca Raíces · Gestión</div><h1>${({overview:'Resumen general',books:'Inventario de libros',loans:'Control de préstamos',users:'Gestión de usuarios',accounting:'Contabilidad',backup:'Copias de seguridad'})[estado.pestanaAdmin]}</h1>
  <p>Control operativo de nuestra biblioteca de demostración.</p></div><div class="admin-badge">${icono('shield','small')} Administrador</div></div>
  <div id="adminPanel">${contenidoAdministracion()}</div></div></div>`;
}
function contenidoAdministracion(){
 if(estado.pestanaAdmin==='backup')return mostrarRespaldosAdmin();
 const datos=estado.datosAdmin[estado.pestanaAdmin];
 if(!datos)return `<div class="loading-section" style="height:250px"><div class="loading-circle"></div><p>Cargando información…</p></div>`;
 if(estado.pestanaAdmin==='overview')return mostrarResumenAdmin(datos);
 if(estado.pestanaAdmin==='books')return mostrarLibrosAdmin(datos);
 if(estado.pestanaAdmin==='loans')return mostrarPrestamosAdmin(datos);
 if(estado.pestanaAdmin==='users')return mostrarUsuariosAdmin(datos);
 if(estado.pestanaAdmin==='accounting')return mostrarContabilidadAdmin(datos);
 return '';
}
function tarjetaResumen(iconName,label,value,sub){return `<div class="stat-card"><span class="stat-icon">${icono(iconName)}</span><p class="stat-label">${label}</p><strong class="stat-number">${value}</strong><p class="stat-sub">${sub}</p></div>`;}
function mostrarResumenAdmin(datos){const resumen=datos.summary, recientes=datos.recent;
 return `<div class="stat-grid">${tarjetaResumen('book','Títulos registrados',resumen.books,`${resumen.copies} ejemplares en total`)}${tarjetaResumen('check','Ejemplares disponibles',resumen.available,'Listos para apartar')}${tarjetaResumen('bag','Reservas pendientes',resumen.reserved,`${resumen.loaned} libros entregados`)}${tarjetaResumen('users','Lectores registrados',resumen.users,`${resumen.overdue} préstamos vencidos`)}</div>
 <div class="admin-card"><div class="admin-card-head"><div><h2>Actividad reciente</h2><p>Últimas reservas y préstamos registrados</p></div><button class="text-link" data-admin-tab="loans">Gestionar ${icono('arrow','small')}</button></div>
 ${recientes.length?`<div class="table-scroll"><table class="data-table"><thead><tr><th>Libro</th><th>Lector</th><th>Estado</th><th>Fecha</th></tr></thead><tbody>${recientes.map(registro=>`<tr><td><strong>${escaparTexto(registro.title)}</strong><small>${escaparTexto(registro.author)}</small></td><td>${escaparTexto(registro.user_name)}</td><td><span class="status ${escaparTexto(registro.display_status)}">${nombresEstado[registro.display_status]||escaparTexto(registro.display_status)}</span></td><td>${formatoFecha(registro.reserved_at)}</td></tr>`).join('')}</tbody></table></div>`:mensajeVacio('Aún no hay actividad','Cuando los lectores reserven libros, verás sus movimientos aquí.')}
 </div><div class="notice">${icono('info')} Ingresos simulados registrados hasta ahora: <strong>${formatoPesos(resumen.income)}</strong>. Los cobros de este prototipo no representan dinero real.</div>`;
}
function mostrarLibrosAdmin(datos) {
  return `
    <div class="admin-card">
      <div class="admin-card-head">
        <div>
          <h2>Catálogo e inventario</h2>
          <p>${datos.books.length} títulos registrados · control de ejemplares</p>
        </div>
        <button class="btn btn-primary btn-sm" data-action="book-create">
          + Nuevo libro
        </button>
      </div>

      <div style="padding: 16px;">
        <label class="search-field">
          ${icono('search')}
          <input
            type="search"
            id="adminBookSearch"
            placeholder="Buscar por título o autor..."
            aria-label="Buscar libros del inventario"
          >
        </label>

        <p id="adminBookCount" style="margin-top:10px;">
          Mostrando ${datos.books.length} libros
        </p>
      </div>

      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>Libro / Autor</th>
              <th>Categoría</th>
              <th>Existencias</th>
              <th>Disponibles</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody id="adminBookRows">
            ${datos.books.map(libro => `
              <tr data-search="${escaparTexto(
                quitarTildes(libro.title + ' ' + libro.author)
              )}">
                <td>
                  <strong>${escaparTexto(libro.title)}</strong>
                  <small>${escaparTexto(libro.author)}</small>
                </td>
                <td>${escaparTexto(libro.category)}</td>
                <td>${libro.total_copies}</td>
                <td>
                  <span class="status ${libro.available_copies > 0 ? '' : 'vencida'}">
                    ${libro.available_copies}
                  </span>
                </td>
                <td>
                  <div class="table-actions">
                    <button data-action="book-edit" data-book-id="${libro.id}">
                      Editar
                    </button>
                  </div>
                </td>
              </tr>
            `).join('')}

            <tr id="adminNoResults" hidden>
              <td colspan="5" style="text-align:center;">
                No se encontraron libros.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>`;
}

 function mostrarPrestamosAdmin(datos){return `<div class="admin-card"><div class="admin-card-head"><div><h2>Movimientos</h2><p>${datos.reservations.length} registros · entrega, devolución y cancelación</p></div><span class="status">Gestión de préstamos</span></div>
 ${datos.reservations.length?`<div class="table-scroll"><table class="data-table"><thead><tr><th>Libro</th><th>Lector</th><th>Estado</th><th>Vence</th><th>Acciones</th></tr></thead><tbody>${datos.reservations.map(registro=>`<tr>
  <td><strong>${escaparTexto(registro.title)}</strong><small>${escaparTexto(registro.reference)}</small></td><td>${escaparTexto(registro.user_name)}<small>${escaparTexto(registro.user_email)}</small></td><td><span class="status ${escaparTexto(registro.display_status)}">${nombresEstado[registro.display_status]||escaparTexto(registro.display_status)}</span></td><td>${formatoFecha(registro.status==='reservada'?registro.pickup_deadline:registro.due_at)}</td><td><div class="table-actions">
  ${registro.status==='reservada'?`<button data-action="loan-act" data-id="${registro.id}" data-loan-action="entregar">Entregar</button><button class="danger" data-action="loan-act" data-id="${registro.id}" data-loan-action="cancelar">Cancelar</button>`:''}
  ${registro.status==='prestada'?`<button data-action="loan-act" data-id="${registro.id}" data-loan-action="devolver">Devolver</button>`:''}
  ${!['reservada','prestada'].includes(registro.status)?'<small>Finalizado</small>':''}
  </div></td></tr>`).join('')}</tbody></table></div>`:mensajeVacio('Sin préstamos todavía','Las reservas confirmadas aparecerán en esta tabla.')}
 </div>`;}
function mostrarUsuariosAdmin(datos){return `<div class="admin-card"><div class="admin-card-head"><div><h2>Lectores y administradores</h2><p>${datos.users.length} cuentas registradas</p></div><span class="status">Acceso restringido</span></div>
 <div class="table-scroll"><table class="data-table"><thead><tr><th>Nombre / Correo</th><th>Rol</th><th>Cuenta</th><th>Préstamos activos</th><th>Acciones</th></tr></thead><tbody>${datos.users.map(u=>`<tr><td><strong>${escaparTexto(u.name)}</strong><small>${escaparTexto(u.email)}</small></td><td>${u.role==='admin'?'Administrador':'Lector'}</td><td><span class="status ${u.active?'':'suspendido'}">${u.active?'Activa':'Suspendida'}</span></td><td>${u.active_reservations}</td><td><div class="table-actions">${u.id!==estado.usuario?.id?`<button data-action="user-toggle" data-id="${u.id}" data-active="${u.active?'false':'true'}" class="${u.active?'danger':''}">${u.active?'Suspender':'Reactivar'}</button>`:'<small>Cuenta actual</small>'}</div></td></tr>`).join('')}</tbody></table></div></div>`;}
function mostrarContabilidadAdmin(datos){const maximo=Math.max(...datos.by_month.map(m=>m.amount),1);
 const grafica=datos.by_month.length?`<div class="finance-chart">${datos.by_month.map(m=>`<div class="finance-bar" style="height:${Math.max(4,Math.round(m.amount/maximo*100))}%" data-amount="${formatoPesos(m.amount)}"><small>${escaparTexto(m.month.slice(5))}/${escaparTexto(m.month.slice(2,4))}</small></div>`).join('')}</div>`:mensajeVacio('Aún sin movimientos','Las reservas con pago de prueba aparecerán aquí.');
 return `<div class="accounting-summary"><div class="finance-card dark"><small>Ingresos simulados acumulados</small><strong>${formatoPesos(datos.total_cop)}</strong><span>Datos ficticios de la actividad</span></div><div class="finance-card"><small>Operaciones aprobadas</small><strong>${datos.operations}</strong><span>Confirmaciones registradas</span></div><div class="finance-card"><small>Valor promedio por operación</small><strong>${formatoPesos(datos.average_cop)}</strong><span>Tarifa demostrativa por libro: ${formatoPesos(estado.tarifa)}</span></div></div>
 <div class="admin-card"><div class="admin-card-head"><div><h2>Ingresos por mes</h2><p>Registro contable de los pagos de demostración</p></div></div><div style="padding:16px 15px 38px">${grafica}</div></div>
 <div class="admin-card"><div class="admin-card-head"><div><h2>Libro de movimientos</h2><p>Referencia, usuario, fecha, método e importe</p></div><button class="btn btn-light btn-sm" data-action="finance-export">${icono('download','small')} Exportar CSV</button></div>
 ${datos.transactions.length?`<div class="table-scroll"><table class="data-table"><thead><tr><th>Referencia</th><th>Cliente</th><th>Fecha</th><th>Método</th><th>Valor</th><th>Estado</th></tr></thead><tbody>${datos.transactions.map(t=>`<tr><td><strong>${escaparTexto(t.reference)}</strong></td><td>${escaparTexto(t.name)}<small>${escaparTexto(t.email)}</small></td><td>${formatoFechaHora(t.created_at)}</td><td>${escaparTexto(nombresPago[t.method]||t.method)}</td><td><strong>${formatoPesos(t.amount_cop)}</strong></td><td><span class="status aprobado">${escaparTexto(t.status)}</span></td></tr>`).join('')}</tbody></table></div>`:mensajeVacio('No hay movimientos todavía','Las confirmaciones de pago simulado se guardarán aquí.')}</div>
 <div class="notice warn">${icono('info')} Contabilidad de práctica: aquí no se procesan pagos reales, no se almacenan tarjetas ni se registran impuestos o movimientos bancarios.</div>`;
}
function mostrarRespaldosAdmin(){return `<div class="admin-card"><div class="admin-card-head"><div><h2>Protege la información</h2><p>Generación y prueba de recuperación de la base de datos SQLite</p></div></div>
  <div class="backup-illustration">${icono('shield')}<div><h3>Una copia de seguridad, más tranquilidad</h3><p>Descarga un respaldo íntegro de libros, usuarios, reservas y movimientos. También puedes probar la recuperación en una base temporal sin modificar los datos existentes.</p></div></div>
  <div class="backup-actions"><button class="btn btn-primary" data-action="backup-download">${icono('download','small')} Descargar respaldo (.sqlite3)</button><button class="btn btn-outline" data-action="backup-verify">${icono('check','small')} Verificar recuperación</button></div>
  <div id="backupResult" class="backup-result">${estado.resultadoRespaldo||''}</div>
  <div class="separator"></div>
  <div class="notice">${icono('info')} La prueba de recuperación crea un archivo temporal, ejecuta <strong>PRAGMA integrity_check</strong> y verifica el contenido de cinco tablas. No sobrescribe la base de datos principal.</div>
  </div>`;
}
const RUTAS_ADMIN={overview:'/api/admin/summary',books:'/api/admin/books',loans:'/api/admin/reservations',users:'/api/admin/users',accounting:'/api/admin/accounting'};
async function actualizarAdministracion(){
 if(!estado.usuario||estado.usuario.role!=='admin'||estado.pestanaAdmin==='backup')return;
 const pestana=estado.pestanaAdmin;
 try{const datos=await pedirAlServidor(RUTAS_ADMIN[pestana]);estado.datosAdmin[pestana]=datos;if(estado.pantalla==='admin'&&estado.pestanaAdmin===pestana)buscarElemento('#adminPanel').innerHTML=contenidoAdministracion();}
 catch(err){mostrarError(err);}
}
function elegirPestanaAdmin(pestana){if(!PESTANAS_ADMIN.some(elemento=>elemento[0]===pestana))return;estado.pestanaAdmin=pestana;mostrarPantalla();actualizarAdministracion();}
function mostrarPantalla(){const pagina=buscarElemento('#app');if(!pagina)return;
 if(estado.pantalla==='home')pagina.innerHTML=mostrarInicio();
 else if(estado.pantalla==='catalog'){pagina.innerHTML=mostrarCatalogo();actualizarLibros();}
 else if(estado.pantalla==='about')pagina.innerHTML=mostrarComoFunciona();
 else if(estado.pantalla==='my')pagina.innerHTML=estado.usuario?mostrarMisPrestamos():mostrarInicio();
 else if(estado.pantalla==='admin')pagina.innerHTML=estado.usuario?.role==='admin'?mostrarAdministracion():mostrarInicio();
 actualizarMenu();
}
function abrirCarrito(){if(!estado.usuario){abrirRegistro('login');return;}estado.carritoAbierto=true;contenidoCarrito();}
function cerrarCarrito(){estado.carritoAbierto=false;buscarElemento('#drawerHost').innerHTML='';}
function contenidoCarrito(){if(!estado.carritoAbierto){buscarElemento('#drawerHost').innerHTML='';return;}
 const monto=estado.carrito.length*estado.tarifa;
 buscarElemento('#drawerHost').innerHTML=`<div class="overlay" data-action="close-drawer" aria-hidden="true"></div><aside class="drawer" role="dialog" aria-modal="true" aria-label="Carrito de reservas">
  <div class="drawer-head"><div><div class="modal-kicker">Tu selección de libros</div><h2>Mi carrito <span style="color:#a7b3a5">(${estado.carrito.length})</span></h2></div><button class="icon-button" aria-label="Cerrar carrito" data-action="close-drawer">${icono('close')}</button></div>
  <div class="drawer-body">${estado.carrito.length?estado.carrito.map(libro=>`<div class="cart-line"><div class="mini-cover cover-${escaparTexto(libro.theme)}">${escaparTexto(libro.title)}</div><div class="cart-line-info"><strong>${escaparTexto(libro.title)}</strong><small>${escaparTexto(libro.author)}</small><span>${formatoPesos(estado.tarifa)} <small style="display:inline">simulado</small></span></div><button class="remove-button" title="Quitar" aria-label="Quitar ${escaparTexto(libro.title)}" data-action="cart-remove" data-book-id="${libro.id}">${icono('close','small')}</button></div>`).join(''):mensajeVacio('Tu carrito espera historias','Explora nuestro catálogo y aparta los libros que te interesen.')}
  ${estado.carrito.length?`<div class="notice">${icono('info')} Puedes reservar hasta 3 libros. El plazo de recogida es de 3 días.</div>`:''}</div>
  <div class="drawer-foot"><div class="drawer-line"><span>Subtotal de demostración</span><strong>${formatoPesos(monto)}</strong></div><p style="font-size:11px;color:#93a193;line-height:1.6;margin:0 0 18px">No se efectuará un cobro real. La tarifa simulada es ${formatoPesos(estado.tarifa)} por libro.</p><button class="btn btn-primary" style="width:100%" data-action="checkout" ${estado.carrito.length?'':'disabled'}>Continuar a pago de prueba ${icono('arrow','small')}</button></div>
 </aside>`;
}
function cerrarVentana(){estado.ventana=null;buscarElemento('#modalHost').innerHTML='';}
function abrirRegistro(mode='login',pendingBook=null){
 if(pendingBook!==null)estado.libroPendiente=pendingBook;
 estado.ventana={type:'auth',mode};mostrarVentana();
}
function abrirCuenta(){if(!estado.usuario){abrirRegistro('login');return;}estado.ventana={type:'account'};mostrarVentana();}
function abrirDetalleLibro(identificador){const libro=estado.libros.find(elemento=>elemento.id===Number(identificador));if(!libro)return;estado.ventana={type:'book',book:libro};mostrarVentana();}
function abrirPagoPrueba(){if(!estado.carrito.length){avisar('Agrega primero un libro a tu carrito.','error');return;}cerrarCarrito();estado.ventana={type:'checkout'};mostrarVentana();}
function abrirFormularioLibro(identificador=null){const libro=identificador?estado.datosAdmin.books?.books?.find(libro=>libro.id===Number(identificador)):null;estado.ventana={type:'book-form',book:libro||null};mostrarVentana();}
function mostrarVentana(){const ventanaActual=estado.ventana;if(!ventanaActual){buscarElemento('#modalHost').innerHTML='';return;}
 let titulo='',contenido='',encabezado='';
 if(ventanaActual.type==='auth'){
  const seRegistra=ventanaActual.mode==='register';titulo=seRegistra?'Empieza a leer con nosotros':'Qué bueno verte de nuevo';
  encabezado=`<div class="modal-kicker">${seRegistra?'Tu cuenta de lector':'Bienvenido de nuevo'}</div>`;
  contenido=`<p class="modal-description">${seRegistra?'Crea una cuenta sencilla para apartar libros y seguir tus préstamos.':'Ingresa para consultar tus reservas y encontrar nuevas historias.'}</p>
   <div class="modal-tabs"><button class="${seRegistra?'':'active'}" data-action="auth-mode" data-mode="login">Iniciar sesión</button><button class="${seRegistra?'active':''}" data-action="auth-mode" data-mode="register">Crear cuenta</button></div>
   <form id="authForm" autocomplete="on">
    ${seRegistra?`<div class="form-group"><label for="authName">Nombre completo</label><input id="authName" name="name" placeholder="Por ejemplo: Ana Pérez" autocomplete="name" minlength="2" maxlength="90" required></div>`:''}
    <div class="form-group"><label for="authEmail">Correo electrónico</label><input id="authEmail" name="email" type="email" placeholder="nombre@correo.com" autocomplete="email" required></div>
    <div class="form-group"><label for="authPassword">Contraseña</label><input id="authPassword" name="password" type="password" placeholder="Mínimo 8 caracteres" autocomplete="${seRegistra?'new-password':'current-password'}" minlength="8" required></div>
    <button type="submit" class="btn btn-primary" style="width:100%">${seRegistra?'Crear mi cuenta':'Iniciar sesión'} ${icono('arrow','small')}</button>
   </form><div class="mini-demo">${icono('info','small')} <strong>Prueba rápida:</strong> lector@raices.local / <code>LectorDemo2026!</code><br> Administrador: admin@raices.local / <code>AdminDemo2026!</code></div>`;
 } else if(ventanaActual.type==='account'){
  titulo='Mi cuenta';encabezado='<div class="modal-kicker">Mi perfil</div>';
  contenido=`<div style="background:#f0f4ed;border-radius:12px;padding:22px"><strong style="font-size:17px">${escaparTexto(estado.usuario.name)}</strong><p style="font-size:12px;color:#829180;margin-top:7px">${escaparTexto(estado.usuario.email)}</p><span class="status" style="margin-top:12px">${estado.usuario.role==='admin'?'Administrador':'Lector'}</span></div>
  <div style="display:flex;gap:9px;margin-top:22px;flex-wrap:wrap"><button class="btn btn-outline" data-action="account-my">${icono('book','small')} Mis préstamos</button>${estado.usuario.role==='admin'?`<button class="btn btn-outline" data-action="account-admin">${icono('grid','small')} Administración</button>`:''}</div>
  <button class="btn btn-ghost" data-action="logout" style="margin-top:15px">${icono('log-out','small')} Cerrar sesión</button>`;
 } else if(ventanaActual.type==='book'){
  const libro=ventanaActual.book;titulo=escaparTexto(libro.title);encabezado=`<div class="modal-kicker">${escaparTexto(libro.category)} · ${escaparTexto(libro.year)}</div>`;
  contenido=`<div style="display:flex;gap:23px;align-items:center"><div style="flex-shrink:0">${portadaLibro(libro)}</div><div><p style="font-size:12px;color:#72917a;font-weight:800">${escaparTexto(libro.author)}</p><p style="font-size:13px;line-height:1.8;color:#6c7a70;margin-top:12px">${escaparTexto(libro.description)}</p></div></div>
  <div class="separator"></div><div style="display:flex;align-items:center;justify-content:space-between;gap:13px"><span class="book-availability ${libro.available_copies<=0?'is-out':''}">${libro.available_copies>0?`${libro.available_copies} ejemplares disponibles`:'No hay ejemplares disponibles'}</span><button class="btn btn-primary btn-sm" ${libro.available_copies<=0?'disabled':''} data-action="book-add" data-book-id="${libro.id}">Apartar libro ${icono('arrow','small')}</button></div>`;
 } else if(ventanaActual.type==='checkout'){
  titulo='Confirma tu reserva';encabezado='<div class="modal-kicker">Último paso · simulación de pago</div>';
  contenido=`<p class="modal-description">Esta es una demostración académica. No te solicitaremos datos financieros ni realizaremos cobros reales.</p>
  <div class="receipt-box">${estado.carrito.map(libro=>`<div class="receipt-box-row"><span>${escaparTexto(libro.title)}</span><strong>${formatoPesos(estado.tarifa)}</strong></div>`).join('')}<div class="separator" style="margin:12px 0"></div><div class="receipt-box-row"><strong>Total simulado</strong><strong>${formatoPesos(estado.carrito.length*estado.tarifa)}</strong></div></div>
  <form id="checkoutForm"><div class="form-group"><label>Método de pago de demostración</label>
   <label class="payment-choice"><input type="radio" name="method" value="pse_demo" checked><span><strong>PSE simulado</strong><small>Aprobación ficticia inmediata</small></span></label>
   <label class="payment-choice"><input type="radio" name="method" value="tarjeta_demo"><span><strong>Tarjeta de prueba</strong><small>Sin datos bancarios ni pasarela</small></span></label>
   <label class="payment-choice"><input type="radio" name="method" value="efectivo_demo"><span><strong>Efectivo de demostración</strong><small>Se registra como confirmado en el sistema</small></span></label>
  </div><label style="display:flex;align-items:center;gap:9px;font-size:11px;color:#8b938a;margin:16px 0 20px"><input type="checkbox" name="simulate_failure"> Simular rechazo para probar el error de pago</label>
  <button class="btn btn-primary" style="width:100%" type="submit">${icono('shield','small')} Confirmar pago simulado ${icono('arrow','small')}</button></form>`;
 } else if(ventanaActual.type==='receipt'){
  const registro=ventanaActual.receipt;titulo='¡Reserva confirmada!';encabezado='';
  contenido=`<div class="receipt-summary"><div class="receipt-check">${icono('check')}</div><h2>¡Tus libros te esperan!</h2><p>Tu pago de demostración se aprobó y guardamos tu reserva.</p></div>
  <div class="receipt-box"><div class="receipt-box-row"><span>Referencia</span><strong>${escaparTexto(registro.reference)}</strong></div><div class="receipt-box-row"><span>Libros apartados</span><strong>${registro.books.length}</strong></div><div class="receipt-box-row"><span>Valor simulado</span><strong>${formatoPesos(registro.amount_cop)}</strong></div><div class="receipt-box-row"><span>Recoger antes del</span><strong>${formatoFecha(registro.pickup_deadline)}</strong></div></div>
  <div class="notice">${icono('info')} La fecha de devolución comienza a contarse cuando administración marque la entrega del libro.</div><button class="btn btn-primary" style="width:100%;margin-top:19px" data-action="receipt-my">Ver mis reservas ${icono('arrow','small')}</button>`;
 } else if(ventanaActual.type==='book-form'){
  const libro=ventanaActual.book;titulo=libro?'Editar libro':'Agregar libro';encabezado='<div class="modal-kicker">Gestión del catálogo</div>';
  contenido=`<form id="bookForm" data-id="${libro?.id||''}"><div class="form-group"><label for="bookTitle">Título</label><input name="title" id="bookTitle" value="${escaparTexto(libro?.title||'')}" maxlength="180" required></div>
  <div class="form-group"><label for="bookAuthor">Autor</label><input name="author" id="bookAuthor" value="${escaparTexto(libro?.author||'')}" maxlength="120" required></div>
  <div class="form-grid"><div class="form-group"><label for="bookCat">Categoría</label><input name="category" id="bookCat" value="${escaparTexto(libro?.category||'')}" maxlength="90" required></div><div class="form-group"><label for="bookYear">Año</label><input name="year" id="bookYear" type="number" value="${libro?.year||2026}" min="1450" max="2027" required></div></div>
  <div class="form-grid"><div class="form-group"><label for="bookCopies">Ejemplares totales</label><input name="total_copies" id="bookCopies" type="number" min="0" max="100000" value="${libro?.total_copies??1}" required><div class="form-hint">No puede bajar de los ejemplares reservados o prestados.</div></div>
  <div class="form-group"><label for="bookTheme">Color de cubierta original</label><select name="theme" id="bookTheme">${['bosque','coral','mostaza','vino','azul','petroleo','terracota','lavanda','verde','crema','ciruela'].map(elemento=>`<option value="${elemento}" ${libro?.theme===elemento?'selected':''}>${elemento}</option>`).join('')}</select></div></div>
  <div class="form-group"><label for="bookDescription">Descripción</label><textarea name="description" id="bookDescription" maxlength="1200">${escaparTexto(libro?.description||'')}</textarea></div>
  <button type="submit" class="btn btn-primary" style="width:100%">Guardar libro ${icono('check','small')}</button></form>`;
 }
 buscarElemento('#modalHost').innerHTML=`<div class="overlay" data-action="close-modal" aria-hidden="true"></div><div class="modal-dialog"><section role="dialog" aria-modal="true" aria-label="${escaparTexto(titulo)}" class="modal-card"><div class="modal-top"><div>${encabezado}<h2 class="modal-heading">${titulo}</h2></div><button class="icon-button" data-action="close-modal" aria-label="Cerrar">${icono('close')}</button></div><div class="modal-content">${contenido}</div></section></div>`;
 setTimeout(()=>{buscarElemento('.modal-card input:not([type=radio]):not([type=checkbox])')?.focus();},20);
}
// Si todavía no hay sesión, primero pedimos el registro y luego apartamos el libro.
async function agregarLibro(identificador){
 if(!estado.usuario){cerrarVentana();abrirRegistro('register',Number(identificador));return;}
 try{const datos=await pedirAlServidor('/api/cart',{method:'POST',body:{book_id:Number(identificador)}});estado.carrito=datos.items;estado.libroPendiente=null;
  cerrarVentana();actualizarMenu();abrirCarrito();avisar('Libro agregado a tu carrito.');}
 catch(err){mostrarError(err);}
}
// Este pago es solo de práctica: no pedimos datos reales de una tarjeta.
async function enviarPagoPrueba(evento){
 const formulario=evento.target,boton=buscarElemento('button[type=submit]',formulario);boton.disabled=true;boton.textContent='Procesando simulación…';
 try{const datos=await pedirAlServidor('/api/checkout',{method:'POST',body:{method:formulario.elements.method.value,simulate_failure:formulario.elements.simulate_failure.checked}});
  estado.carrito=[];actualizarMenu();await cargarCatalogo();estado.ventana={type:'receipt',receipt:datos};mostrarVentana();mostrarPantalla();avisar('Pago de prueba confirmado. ¡Reserva creada!');}
 catch(err){mostrarError(err);boton.disabled=false;boton.innerHTML=`${icono('shield','small')} Confirmar pago simulado`;}
}
async function enviarRegistro(evento){
 const formulario=evento.target,botonEnviar=buscarElemento('button[type=submit]',formulario);botonEnviar.disabled=true;botonEnviar.textContent='Validando…';
 const seRegistra=estado.ventana?.mode==='register';
 const datosEnvio={email:formulario.elements.email.value.trim(),password:formulario.elements.password.value};
 if(seRegistra)datosEnvio.name=formulario.elements.name.value.trim();
 try{const datos=await pedirAlServidor(seRegistra?'/api/register':'/api/login',{method:'POST',body:datosEnvio});estado.usuario=datos.user;estado.tokenSeguridad=datos.csrf;
  const pendiente=estado.libroPendiente;estado.libroPendiente=null;cerrarVentana();await cargarCarrito();actualizarMenu();mostrarPantalla();avisar(`¡Bienvenido${seRegistra?'':' de nuevo'} a Biblioteca Raíces!`);
  if(pendiente)await agregarLibro(pendiente);else if(estado.usuario.role==='admin')irA('admin');
 }catch(err){mostrarError(err);botonEnviar.disabled=false;botonEnviar.textContent=seRegistra?'Crear mi cuenta':'Iniciar sesión';}
}
async function guardarLibro(evento){
 const formulario=evento.target;const datos=Object.fromEntries(new FormData(formulario).entries());datos.total_copies=Number(datos.total_copies);datos.year=Number(datos.year);
 const idLibro=formulario.dataset.id;try{await pedirAlServidor(idLibro?`/api/admin/books/${idLibro}`:'/api/admin/books',{method:idLibro?'PATCH':'POST',body:datos});cerrarVentana();await cargarCatalogo();await actualizarAdministracion();avisar('Libro guardado correctamente.');}
 catch(err){mostrarError(err);}
}
async function procesarAccion(accion,elemento){
 const identificador=Number(elemento.dataset.bookId||elemento.dataset.id||0);
 switch(accion){
  case 'mobile-menu':estado.menuMovil=!estado.menuMovil;buscarElemento('#mainNav').classList.toggle('open',estado.menuMovil);break;
  case 'cart':abrirCarrito();break;
  case 'auth':estado.usuario?abrirCuenta():abrirRegistro('login');break;
  case 'close-modal':cerrarVentana();break;
  case 'close-drawer':cerrarCarrito();break;
  case 'auth-mode':estado.ventana={type:'auth',mode:elemento.dataset.mode};mostrarVentana();break;
  case 'logout':{
   try{await pedirAlServidor('/api/logout',{method:'POST'});estado.usuario=null;estado.carrito=[];estado.misPrestamos=[];estado.datosAdmin={};estado.libroPendiente=null;cerrarVentana();cerrarCarrito();
    const datos=await pedirAlServidor('/api/session');estado.tokenSeguridad=datos.csrf;irA('home');avisar('Cerraste sesión correctamente.');}
   catch(err){mostrarError(err);}break;}
  case 'account-my':cerrarVentana();irA('my');break;
  case 'account-admin':cerrarVentana();irA('admin');break;
  case 'book-add':await agregarLibro(elemento.dataset.bookId);break;
  case 'book-detail':abrirDetalleLibro(elemento.dataset.bookId);break;
  case 'cart-remove':try{const datos=await pedirAlServidor(`/api/cart/${identificador}`,{method:'DELETE'});estado.carrito=datos.items;actualizarMenu();contenidoCarrito();avisar('Libro retirado del carrito.');}catch(err){mostrarError(err);}break;
  case 'checkout':abrirPagoPrueba();break;
  case 'receipt-my':cerrarVentana();irA('my');break;
  case 'cancel-reservation':
   if(!confirm('¿Deseas cancelar esta reserva? Se liberará el ejemplar, pero no habrá un reembolso real porque el pago fue simulado.'))break;
   try{await pedirAlServidor(`/api/my/reservations/${elemento.dataset.reservationId}/cancel`,{method:'POST'});await actualizarMisPrestamos();await cargarCatalogo();avisar('Reserva cancelada.');}catch(err){mostrarError(err);}break;
  case 'book-create':abrirFormularioLibro();break;
  case 'book-edit':abrirFormularioLibro(identificador);break;
  case 'user-toggle':{
   const activar=elemento.dataset.active==='true';
   if(!confirm(activar?'¿Reactivar esta cuenta?':'¿Suspender esta cuenta de lector?'))break;
   try{await pedirAlServidor(`/api/admin/users/${identificador}`,{method:'PATCH',body:{active:activar}});await actualizarAdministracion();avisar('Estado del usuario actualizado.');}catch(err){mostrarError(err);}break;}
  case 'loan-act':{
   const accionPrestamo=elemento.dataset.loanAction;
   if(!confirm(`¿Confirmas la acción «${accionPrestamo}» sobre este préstamo?`))break;
   try{await pedirAlServidor(`/api/admin/reservations/${identificador}`,{method:'PATCH',body:{action:accionPrestamo}});await cargarCatalogo();await actualizarAdministracion();avisar('Estado del préstamo actualizado.');}catch(err){mostrarError(err);}break;}
  case 'finance-export':descargarArchivo('/api/admin/accounting/export');break;
  case 'backup-download':descargarArchivo('/api/admin/backup');avisar('Descargando respaldo de la base de datos.');break;
  case 'backup-verify':{
   elemento.disabled=true;elemento.textContent='Verificando…';
   try{const registro=await pedirAlServidor('/api/admin/backup/verify',{method:'POST'});estado.resultadoRespaldo=`<div class="notice">${icono('check')} <div><strong>Restauración verificada correctamente.</strong><br>Integridad: ${escaparTexto(registro.integrity)} · ${registro.backup_bytes.toLocaleString('es-CO')} bytes · ${escaparTexto(registro.verified_at)}<br>Registros: ${Object.entries(registro.tables).map(([k,v])=>`${escaparTexto(k)} (${v})`).join(', ')}.</div></div>`;buscarElemento('#backupResult').innerHTML=estado.resultadoRespaldo;avisar('Prueba de recuperación exitosa.');}
   catch(err){mostrarError(err);}finally{elemento.disabled=false;elemento.innerHTML=`${icono('check','small')} Verificar recuperación`;}break;}
 }
}
function descargarArchivo(ruta){const enlace=document.createElement('a');enlace.href=ruta;document.body.appendChild(enlace);enlace.click();enlace.remove();}

document.addEventListener('click', async (evento)=>{
 const elemento=evento.target.closest('[data-action],[data-nav],[data-category],[data-admin-tab],[data-catalog-filter]');
 if(!elemento)return;
 if(elemento.dataset.action){evento.preventDefault();await procesarAccion(elemento.dataset.action,elemento);return;}
 if(elemento.dataset.adminTab){evento.preventDefault();elegirPestanaAdmin(elemento.dataset.adminTab);return;}
 if(elemento.dataset.category){estado.categoria=elemento.dataset.category;estado.busqueda='';irA('catalog');return;}
 if(elemento.dataset.catalogFilter){estado.categoria=elemento.dataset.catalogFilter;actualizarLibros();return;}
 if(elemento.dataset.nav){irA(elemento.dataset.nav);return;}
});
document.addEventListener('submit',async (evento)=>{
 if(evento.target.id==='authForm'){evento.preventDefault();await enviarRegistro(evento);}
 else if(evento.target.id==='checkoutForm'){evento.preventDefault();await enviarPagoPrueba(evento);}
 else if(evento.target.id==='bookForm'){evento.preventDefault();await guardarLibro(evento);}
});
document.addEventListener('input', (evento) => {
  if (evento.target.id !== 'adminBookSearch') return;

  const texto = quitarTildes(evento.target.value.trim());
  const filas = document.querySelectorAll(
    '#adminBookRows tr[data-search]'
  );

  let encontrados = 0;

  filas.forEach(fila => {
    const coincide = fila.dataset.search.includes(texto);
    fila.hidden = !coincide;
    if (coincide) encontrados++;
  });

  document.getElementById('adminBookCount').textContent =
    `Mostrando ${encontrados} de ${filas.length} libros`;

  document.getElementById('adminNoResults').hidden =
    encontrados !== 0;
});
document.addEventListener('input',(evento)=>{
 if(evento.target.id==='catalogSearch'){estado.busqueda=evento.target.value;actualizarLibros();}
});
document.addEventListener('change', (evento) => {

  if (evento.target.id === 'catalogSort') {
    estado.orden = evento.target.value;
    actualizarLibros();
  }

  if (evento.target.id === 'onlyAvailable') {
    estado.soloDisponibles = evento.target.checked;
    actualizarLibros();
  }

});
document.addEventListener('change', (evento) => {
  if (evento.target.id === 'loanStatusFilter') {
    estado.filtroPrestamos = evento.target.value;

    const contenedor = document.getElementById('myReservations');

    if (contenedor) {
      contenedor.innerHTML = contenidoMisPrestamos();
    }
  }
});
document.addEventListener('click', (evento) => {
  if (evento.target.closest('#resetCatalogFilters')) {
    restablecerFiltrosCatalogo();
  }
});
document.addEventListener('keydown',(evento)=>{if(evento.key==='Escape'){if(estado.ventana)cerrarVentana();else if(estado.carritoAbierto)cerrarCarrito();}});
window.addEventListener('popstate',()=>{
 const pantalla=location.hash.slice(1);estado.pantalla=['home','catalog','about','my','admin'].includes(pantalla)?pantalla:'home';mostrarPantalla();if(estado.pantalla==='my')actualizarMisPrestamos();if(estado.pantalla==='admin')actualizarAdministracion();
});

// Al abrir la página traemos los libros y revisamos si hay alguien con sesión abierta.
async function iniciarPagina(){
 try{
  const resumen=await pedirAlServidor('/api/session');estado.usuario=resumen.user;estado.tokenSeguridad=resumen.csrf;estado.tarifa=resumen.fee_cop;
  await Promise.all([cargarCatalogo(),cargarCarrito()]);
  const rutaHash=location.hash.slice(1);
  if(['home','catalog','about','my','admin'].includes(rutaHash))estado.pantalla=rutaHash;
  if(estado.pantalla==='my'&&!estado.usuario)estado.pantalla='home';
  if(estado.pantalla==='admin'&&estado.usuario?.role!=='admin')estado.pantalla='home';
  mostrarPantalla();if(estado.pantalla==='my')actualizarMisPrestamos();if(estado.pantalla==='admin')actualizarAdministracion();
 }catch(err){
  console.error('Error cargando aplicación',err);
  buscarElemento('#app').innerHTML=`<section class="section container">${mensajeVacio('No pudimos conectar','Asegúrate de iniciar el servidor con python servidor.py y vuelve a cargar la página.')}<div class="center"><button class="btn btn-primary" onclick="location.reload()">Reintentar</button></div></section>`;
 }
}
iniciarPagina();
