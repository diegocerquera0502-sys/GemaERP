// =====================================================================
// LÓGICA DE CLIENTE WEB - APIShoes
// Conexión con FastAPI Backend (http://127.0.0.1:8000)
// =====================================================================

const API_URL = 'http://127.0.0.1:8000';

// VARIABLES DE ESTADO
let products = [];
let cart = [];
let selectedPaymentMethod = 'EFECTIVO';
let poLines = [];
let adjLines = [];
let entryLines = [];

// ELEMENTOS DEL DOM
const apiStatusText = document.getElementById('api-status-text');
const apiStatusIndicator = document.querySelector('.status-indicator');
const currentDateEl = document.getElementById('current-date');

// AL CARGAR EL DOCUMENTO
document.addEventListener('DOMContentLoaded', () => {
    setupNavigation();
    setupEventListeners();
    checkLoginStatus();
    checkApiConnection();
});

// COMPROBACIÓN DE CONEXIÓN CON BACKEND API
async function checkApiConnection() {
    try {
        const response = await fetch(`${API_URL}/`);
        if (response.ok) {
            apiStatusText.innerText = 'CONECTADO A LA API';
            apiStatusIndicator.className = 'status-indicator online';
            apiStatusIndicator.style.borderColor = '';
            apiStatusIndicator.style.backgroundColor = '';
            const dot = apiStatusIndicator.querySelector('.dot');
            if (dot) {
                dot.style.backgroundColor = '';
                dot.style.boxShadow = '';
            }
        } else {
            setOfflineStatus();
        }
    } catch (e) {
        setOfflineStatus();
    }
}

function setOfflineStatus() {
    apiStatusText.innerText = 'API DESCONECTADA (MOCK ACTIVO)';
    apiStatusIndicator.className = 'status-indicator offline';
    apiStatusIndicator.style.borderColor = 'rgba(239, 68, 68, 0.2)';
    apiStatusIndicator.style.backgroundColor = 'rgba(239, 68, 68, 0.1)';
    const dot = apiStatusIndicator.querySelector('.dot');
    if (dot) {
        dot.style.backgroundColor = '#ef4444';
        dot.style.boxShadow = '0 0 8px #ef4444';
    }
}

// GESTIÓN DE TOKEN Y PETICIONES AUTENTICADAS
function getAuthHeaders() {
    const token = localStorage.getItem('apishoes_token');
    return token ? { 'Authorization': `Bearer ${token}` } : {};
}

async function apiFetch(endpoint, options = {}) {
    options.headers = {
        ...options.headers,
        ...getAuthHeaders()
    };
    
    try {
        const response = await fetch(`${API_URL}${endpoint}`, options);
        if (response.status === 401 || response.status === 403) {
            logout();
            throw new Error("Sesión expirada o no autorizada.");
        }
        return response;
    } catch (e) {
        console.error(`Error de red en apiFetch a ${endpoint}:`, e);
        throw e;
    }
}

function logout() {
    localStorage.removeItem('apishoes_token');
    localStorage.removeItem('apishoes_user');
    document.getElementById('login-screen').classList.add('active');
    cart = [];
    renderCart();
}

function checkLoginStatus() {
    const token = localStorage.getItem('apishoes_token');
    const userStr = localStorage.getItem('apishoes_user');
    
    if (!token || !userStr) {
        document.getElementById('login-screen').classList.add('active');
        return false;
    }
    
    try {
        const user = JSON.parse(userStr);
        document.getElementById('profile-user-name').innerText = user.nombre;
        document.getElementById('profile-user-role').innerText = user.rol === 'ADMIN' ? 'Administrador' : 'Operador';
        document.getElementById('login-screen').classList.remove('active');
        
        applyRBAC(user.rol);
        initApp();
        return true;
    } catch (e) {
        logout();
        return false;
    }
}

function applyRBAC(rol) {
    const navItems = document.querySelectorAll('.nav-menu .nav-item');
    navItems.forEach(item => {
        const tab = item.getAttribute('data-tab');
        let allowed = false;
        if (rol === 'ADMIN') {
            allowed = true;
        } else if (rol === 'OPERADOR') {
            allowed = (tab === 'pos' || tab === 'inventario' || tab === 'clientes');
        } else if (rol === 'AUDITOR') {
            allowed = (tab === 'pos' || tab === 'inventario' || tab === 'clientes' || tab === 'reportes');
        }
        item.style.display = allowed ? 'flex' : 'none';
    });

    const btnAddShoe = document.getElementById('btn-add-shoe');
    const btnAddCustomer = document.getElementById('btn-add-customer');
    const btnCheckout = document.getElementById('btn-checkout');
    
    if (rol === 'ADMIN') {
        if (btnAddShoe) btnAddShoe.style.display = 'block';
        if (btnAddCustomer) btnAddCustomer.style.display = 'block';
        if (btnCheckout) btnCheckout.style.display = 'block';
    } else if (rol === 'OPERADOR') {
        if (btnAddShoe) btnAddShoe.style.display = 'none';
        if (btnAddCustomer) btnAddCustomer.style.display = 'block';
        if (btnCheckout) btnCheckout.style.display = 'block';
    } else if (rol === 'AUDITOR') {
        if (btnAddShoe) btnAddShoe.style.display = 'none';
        if (btnAddCustomer) btnAddCustomer.style.display = 'none';
        if (btnCheckout) btnCheckout.style.display = 'none';
    }
    
    applyTableRBAC();
}

function applyTableRBAC() {
    const userStr = localStorage.getItem('apishoes_user');
    if (!userStr) return;
    const user = JSON.parse(userStr);
    const adminOnlyCols = document.querySelectorAll('.admin-only-col');
    adminOnlyCols.forEach(col => {
        col.style.display = (user.rol === 'ADMIN') ? '' : 'none';
    });
}

// INICIALIZACIÓN DE DATOS REALES
async function initApp() {
    const options = { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' };
    currentDateEl.innerText = new Date().toLocaleDateString('es-ES', options).toUpperCase();
    
    await loadProducts();
    await loadCustomers();
    
    const userStr = localStorage.getItem('apishoes_user');
    if (userStr) {
        const user = JSON.parse(userStr);
        if (user.rol === 'ADMIN') {
            await loadSuppliers();
            updateReports();
        }
    }
}

// NAVEGACIÓN ENTRE TABS
function setupNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    const tabPanes = document.querySelectorAll('.tab-pane');

    navItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            
            navItems.forEach(nav => nav.classList.remove('active'));
            item.classList.add('active');

            tabPanes.forEach(pane => pane.classList.remove('active'));
            const targetTab = item.getAttribute('data-tab');
            document.getElementById(`tab-${targetTab}`).classList.add('active');
            
            if (targetTab === 'inventario') {
                loadProducts();
            } else if (targetTab === 'proveedores') {
                loadSuppliers();
            } else if (targetTab === 'clientes') {
                loadCustomers();
            } else if (targetTab === 'reportes') {
                updateReports();
            } else if (targetTab === 'ajustes') {
                loadAdjustments();
            } else if (targetTab === 'compras') {
                loadPurchases();
            } else if (targetTab === 'usuarios') {
                loadUsers();
            }
        });
    });
}

// CARGA DE DATOS DESDE LA API
async function loadProducts() {
    try {
        const response = await apiFetch('/productos');
        if (response.ok) {
            products = await response.json();
        } else {
            loadMockProducts();
        }
    } catch (e) {
        loadMockProducts();
    }
    renderCatalog();
    renderInventoryTable();
}

async function loadSuppliers() {
    try {
        const response = await apiFetch('/proveedores');
        if (response.ok) {
            const suppliers = await response.json();
            renderSuppliersTable(suppliers);
        } else {
            renderMockSuppliers();
        }
    } catch (e) {
        renderMockSuppliers();
    }
}

async function loadCustomers() {
    try {
        const response = await apiFetch('/clientes');
        if (response.ok) {
            const customers = await response.json();
            renderCustomersTable(customers);
            populateCustomersDropdown(customers);
        } else {
            renderMockCustomers();
        }
    } catch (e) {
        renderMockCustomers();
    }
}

async function updateReports() {
    try {
        const response = await apiFetch('/reportes/dashboard');
        if (response.ok) {
            const data = await response.json();
            document.getElementById('report-sales-today').innerText = `$ ${data.ventas_hoy.toLocaleString(undefined, {minimumFractionDigits: 2})}`;
            document.getElementById('report-stock-qty').innerText = `${data.stock_pares} pares`;
            document.getElementById('report-transactions-count').innerText = data.transacciones_hoy;
        } else {
            fallbackReports();
        }
    } catch (e) {
        fallbackReports();
    }
    
    // Cargar reportes detallados
    await loadAsesoresReport();
    await loadVentasRecientes();
}

function fallbackReports() {
    let stockTotal = 0;
    products.forEach(p => stockTotal += p.stock_actual);
    document.getElementById('report-stock-qty').innerText = `${stockTotal} pares`;
    document.getElementById('report-sales-today').innerText = `$ 0.00`;
    document.getElementById('report-transactions-count').innerText = `0`;
}

// MOCKS DE CONTINGENCIA
function loadMockProducts() {
    products = [
        { id: 1, sku: '7701234567890', referencia: 'NKE-AIR-MAX', nombre: 'TENIS NIKE AIR MAX', color: 'NEGRO/ROJO', talla: '39', stock_actual: 12, precio_venta: 380000, costo_promedio: 190000, porcentaje_iva: 19 },
        { id: 2, sku: '7701234567891', referencia: 'NKE-AIR-MAX', nombre: 'TENIS NIKE AIR MAX', color: 'BLANCO', talla: '38', stock_actual: 4, precio_venta: 380000, costo_promedio: 190000, porcentaje_iva: 19 },
        { id: 3, sku: '7701234567892', referencia: 'ADID-RUN', nombre: 'ZAPATILLAS ADIDAS ULTRA BOOST', color: 'AZUL/GRIS', talla: '40', stock_actual: 2, precio_venta: 420000, costo_promedio: 210000, porcentaje_iva: 19 },
        { id: 4, sku: '7701234567893', referencia: 'ADID-RUN', nombre: 'ZAPATILLAS ADIDAS ULTRA BOOST', color: 'GRIS', talla: '41', stock_actual: 0, precio_venta: 420000, costo_promedio: 210000, porcentaje_iva: 19 },
        { id: 5, sku: '7701234567894', referencia: 'PMA-SUEDE', nombre: 'ZAPATOS PUMA SUEDE CLASSIC', color: 'NEGRO/BLANCO', talla: '37', stock_actual: 20, precio_venta: 250000, costo_promedio: 120000, porcentaje_iva: 19 }
    ];
}

function renderMockSuppliers() {
    const mock = [
        { nit: '800.123.456-1', razon_social: 'DISTRIBUIDORA DE CALZADO DE COLOMBIA SAS', telefono: '6013334444', email: 'ventas@districalzado.com', ciudad: 'BOGOTÁ', lead_time_dias: 5 }
    ];
    renderSuppliersTable(mock);
}

function renderMockCustomers() {
    const mock = [
        { id: 1, nit: '222222222222', nombre: 'CONSUMIDOR FINAL', telefono: '-', email: '-', ciudad: 'BOGOTA', fecha_creacion: new Date() }
    ];
    renderCustomersTable(mock);
    populateCustomersDropdown(mock);
}

// RENDERIZADO DE TABLAS
function renderCatalog(filteredList = null) {
    const list = document.getElementById('pos-products-list');
    list.innerHTML = '';

    const listToRender = filteredList !== null ? filteredList : products;

    if (listToRender.length === 0) {
        list.innerHTML = `
            <div class="empty-cart-message" style="grid-column: span 3; padding: 40px;">
                <i class="fa-solid fa-shoe-prints"></i>
                <p>No se encontraron zapatos</p>
                <span>Intenta con otra búsqueda</span>
            </div>
        `;
        return;
    }

    listToRender.forEach(p => {
        const isLowStock = p.stock_actual <= 3;
        const isOutOfStock = p.stock_actual === 0;

        const card = document.createElement('div');
        card.className = `product-card ${isOutOfStock ? 'out-of-stock' : ''}`;
        if (isOutOfStock) {
            card.style.opacity = '0.5';
            card.style.pointerEvents = 'none';
        }
        
        const imgUrl = p.imagen ? `${API_URL}${p.imagen}` : `${API_URL}/uploads/default_shoe.png`;
        
        card.innerHTML = `
            <div class="product-card-img" style="background-image: url('${imgUrl}'); height: 110px; background-size: cover; background-position: center; border-radius: var(--radius-sm); margin-bottom: 4px; position: relative; border: 1px solid rgba(255,255,255,0.05);">
                <span class="product-ref" style="position: absolute; top: 4px; right: 4px; background: rgba(0,0,0,0.6); color: white; padding: 2px 4px; border-radius: 4px; font-size: 9px; align-self: auto; flex-shrink: 0; font-weight: 600;">${p.referencia}</span>
            </div>
            <span class="product-brand" style="font-size: 9px; text-transform: uppercase; color: var(--secondary); font-weight: 700; display: block; margin-bottom: -4px; letter-spacing: 0.5px;">${p.sub_linea || 'GENERAL'}</span>
            <h3 class="product-name" style="margin: 0; font-size: 13px; line-height: 1.3; font-weight: 600; text-overflow: ellipsis; overflow: hidden; white-space: nowrap;">${p.nombre}</h3>
            <div class="product-specs" style="display: flex; gap: 4px; flex-wrap: wrap;">
                <span class="spec-tag" style="font-size: 10px; padding: 2px 6px;">${p.color}</span>
                <span class="spec-tag" style="font-size: 10px; padding: 2px 6px;">T: ${p.talla}</span>
                <span class="spec-tag" style="font-size: 10px; padding: 2px 6px; background: rgba(255,255,255,0.05); color: var(--text-muted);">${p.linea || 'ZAPATOS'}</span>
            </div>
            <div class="product-footer" style="margin-top: auto; display: flex; justify-content: space-between; align-items: center;">
                <span class="product-price" style="font-size: 14px; font-weight: 700; color: var(--text-main);">$ ${p.precio_venta.toLocaleString()}</span>
                <span class="product-stock ${isLowStock ? 'low-stock' : ''}" style="font-size: 10px;">
                    ${isOutOfStock ? 'AGOTADO' : `Stock: ${p.stock_actual}`}
                </span>
            </div>
        `;

        if (!isOutOfStock) {
            card.addEventListener('click', () => addToCart(p));
        }

        list.appendChild(card);
    });
}

function renderInventoryTable() {
    const tbody = document.getElementById('inventory-table-body');
    tbody.innerHTML = '';

    products.forEach(p => {
        const isLow = p.stock_actual <= 3;
        
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><strong>${p.sku}</strong></td>
            <td>${p.referencia}</td>
            <td>${p.nombre}</td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${p.color}</span></td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${p.talla}</span></td>
            <td><span class="badge ${isLow ? 'low-stock' : ''}">${p.stock_actual} pares</span></td>
            <td><strong>$ ${p.precio_venta.toLocaleString()}</strong></td>
            <td>${p.porcentaje_iva}%</td>
            <td><span class="badge">${p.stock_actual > 0 ? 'ACTIVO' : 'AGOTADO'}</span></td>
            <td class="admin-only-col">
                <button class="action-btn-danger" onclick="desactivarProducto(${p.id})" title="Desactivar Zapato">
                    <i class="fa-solid fa-trash-can"></i>
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
    applyTableRBAC();
}

function renderSuppliersTable(suppliers) {
    const tbody = document.getElementById('suppliers-table-body');
    tbody.innerHTML = '';
    
    suppliers.forEach(s => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><strong>${s.nit}</strong></td>
            <td>${s.razon_social}</td>
            <td>${s.telefono || '-'}</td>
            <td>${s.email || '-'}</td>
            <td>${s.ciudad || '-'}</td>
            <td>${s.lead_time_dias} días</td>
            <td class="admin-only-col">
                <button class="action-btn-danger" onclick="desactivarProveedor(${s.id})" title="Desactivar Proveedor">
                    <i class="fa-solid fa-trash-can"></i>
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
    applyTableRBAC();
}

function renderCustomersTable(customers) {
    const tbody = document.getElementById('customers-table-body');
    tbody.innerHTML = '';
    
    customers.forEach(c => {
        const tr = document.createElement('tr');
        const deleteButton = c.id === 1 ? '' : `
            <button class="action-btn-danger" onclick="desactivarCliente(${c.id})" title="Desactivar Cliente">
                <i class="fa-solid fa-trash-can"></i>
            </button>
        `;
        tr.innerHTML = `
            <td><strong>${c.nit}</strong></td>
            <td>${c.nombre}</td>
            <td>${c.telefono || '-'}</td>
            <td>${c.email || '-'}</td>
            <td>${c.ciudad || '-'}</td>
            <td>${c.fecha_creacion ? new Date(c.fecha_creacion).toLocaleDateString() : '-'}</td>
            <td class="admin-only-col">
                ${deleteButton}
            </td>
        `;
        tbody.appendChild(tr);
    });
    applyTableRBAC();
}

function populateCustomersDropdown(customers) {
    const select = document.getElementById('cart-customer');
    const selectedVal = select.value;
    select.innerHTML = '';
    
    customers.forEach(c => {
        const option = document.createElement('option');
        option.value = c.id;
        option.innerText = `${c.nombre} - NIT ${c.nit}`;
        select.appendChild(option);
    });
    
    if (selectedVal && select.querySelector(`option[value="${selectedVal}"]`)) {
        select.value = selectedVal;
    }
}

// CARRITO Y VENTA POS
function addToCart(product) {
    const userStr = localStorage.getItem('apishoes_user');
    if (userStr) {
        const user = JSON.parse(userStr);
        if (user.rol === 'AUDITOR') {
            alert('El rol AUDITOR no tiene permisos para agregar productos al carrito o realizar ventas.');
            return;
        }
    }
    const existIdx = cart.findIndex(it => it.id === product.id);
    
    if (existIdx > -1) {
        if (cart[existIdx].qty + 1 > product.stock_actual) {
            alert(`No puedes vender más de ${product.stock_actual} unidades de este zapato (stock máximo alcanzado).`);
            return;
        }
        cart[existIdx].qty += 1;
    } else {
        cart.push({
            id: product.id,
            sku: product.sku,
            nombre: product.nombre,
            color: product.color,
            talla: product.talla,
            precio: product.precio_venta,
            iva_porc: product.porcentaje_iva,
            qty: 1
        });
    }
    renderCart();
}

function renderCart() {
    const list = document.getElementById('cart-items-list');
    const btnCheckout = document.getElementById('btn-checkout');
    
    if (cart.length === 0) {
        list.innerHTML = `
            <div class="empty-cart-message">
                <i class="fa-solid fa-cart-shopping"></i>
                <p>El carrito de compras está vacío</p>
                <span>Selecciona zapatos del catálogo o escanea un código de barras</span>
            </div>
        `;
        document.getElementById('cart-subtotal').innerText = '$ 0.00';
        document.getElementById('cart-iva').innerText = '$ 0.00';
        document.getElementById('cart-total').innerText = '$ 0.00';
        btnCheckout.disabled = true;
        return;
    }

    list.innerHTML = '';
    btnCheckout.disabled = false;

    let totalBruto = 0;
    let totalIva = 0;

    cart.forEach((it, idx) => {
        const itemTotal = it.precio * it.qty;
        const ivaValue = itemTotal - (itemTotal / (1 + it.iva_porc / 100));
        const brutoValue = itemTotal - ivaValue;
        
        totalBruto += brutoValue;
        totalIva += ivaValue;

        const itemEl = document.createElement('div');
        itemEl.className = 'cart-item';
        itemEl.innerHTML = `
            <div class="cart-item-info">
                <span class="cart-item-name">${it.nombre}</span>
                <span class="cart-item-details">Ref/Talla: ${it.color} / T: ${it.talla}</span>
                <span class="cart-item-price">$ ${it.precio.toLocaleString()}</span>
            </div>
            <div class="cart-item-qty">
                <button class="qty-btn" onclick="updateQty(${idx}, -1)">&minus;</button>
                <span>${it.qty}</span>
                <button class="qty-btn" onclick="updateQty(${idx}, 1)">&plus;</button>
            </div>
            <button class="remove-item-btn" onclick="removeCartItem(${idx})">
                <i class="fa-solid fa-circle-minus"></i>
            </button>
        `;
        list.appendChild(itemEl);
    });

    const netTotal = totalBruto + totalIva;

    document.getElementById('cart-subtotal').innerText = `$ ${totalBruto.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
    document.getElementById('cart-iva').innerText = `$ ${totalIva.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
    document.getElementById('cart-total').innerText = `$ ${netTotal.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
}

window.updateQty = (idx, delta) => {
    const item = cart[idx];
    const prod = products.find(p => p.id === item.id);
    
    if (item.qty + delta <= 0) {
        removeCartItem(idx);
        return;
    }
    
    if (prod && item.qty + delta > prod.stock_actual) {
        alert(`No hay stock suficiente. Máximo disponible: ${prod.stock_actual} pares.`);
        return;
    }
    
    item.qty += delta;
    renderCart();
};

window.removeCartItem = (idx) => {
    cart.splice(idx, 1);
    renderCart();
};

// CONFIGURACIÓN DE LISTENERS
function setupEventListeners() {
    // FORMULARIO DE LOGIN
    document.getElementById('form-login').addEventListener('submit', async (e) => {
        e.preventDefault();
        const username = document.getElementById('login-username').value;
        const password = document.getElementById('login-password').value;
        
        try {
            const response = await fetch(`${API_URL}/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, password })
            });
            
            if (response.ok) {
                const data = await response.json();
                localStorage.setItem('apishoes_token', data.access_token);
                localStorage.setItem('apishoes_user', JSON.stringify(data.user));
                
                document.getElementById('profile-user-name').innerText = data.user.nombre;
                document.getElementById('profile-user-role').innerText = data.user.rol === 'ADMIN' ? 'Administrador' : 'Operador';
                document.getElementById('login-screen').classList.remove('active');
                
                document.getElementById('form-login').reset();
                applyRBAC(data.user.rol);
                await initApp();
                alert(`¡Bienvenido al sistema, ${data.user.nombre}!`);
            } else {
                const err = await response.json();
                alert(`Error de ingreso: ${err.detail || 'Credenciales inválidas.'}`);
            }
        } catch (err) {
            alert('Error de conexión al servidor backend.');
        }
    });

    // LOGOUT
    document.getElementById('btn-logout').addEventListener('click', (e) => {
        e.preventDefault();
        if (confirm('¿Está seguro de que desea salir del sistema?')) {
            logout();
        }
    });

    // BUSCADOR DINÁMICO EN POS
    document.getElementById('global-search').addEventListener('input', (e) => {
        const term = e.target.value.toLowerCase().trim();
        if (!term) {
            renderCatalog(products);
            return;
        }
        
        const filtered = products.filter(p => 
            p.sku.toLowerCase().includes(term) ||
            p.referencia.toLowerCase().includes(term) ||
            p.nombre.toLowerCase().includes(term) ||
            (p.color && p.color.toLowerCase().includes(term)) ||
            (p.talla && p.talla.toString().includes(term))
        );
        renderCatalog(filtered);
    });

    // MODAL REGISTRO ZAPATO
    const modalAddShoe = document.getElementById('modal-add-shoe-overlay');
    const skuInput = document.getElementById('shoe-sku');
    const photoFileInput = document.getElementById('shoe-photo-file');
    const photoUrlInput = document.getElementById('shoe-photo-url');
    const photoPreview = document.getElementById('shoe-photo-preview');
    const photoPreviewIcon = document.getElementById('shoe-photo-preview-icon');

    document.getElementById('btn-add-shoe').addEventListener('click', () => {
        modalAddShoe.classList.add('active');
        if (skuInput) {
            skuInput.value = '[AUTO-GENERADO]';
            skuInput.disabled = true;
        }
    });

    photoFileInput.addEventListener('change', async (e) => {
        const file = e.target.files[0];
        if (!file) return;

        const formData = new FormData();
        formData.append('file', file);

        try {
            const token = localStorage.getItem('apishoes_token');
            const response = await fetch(`${API_URL}/productos/upload-image`, {
                method: 'POST',
                headers: token ? { 'Authorization': `Bearer ${token}` } : {},
                body: formData
            });

            if (response.ok) {
                const data = await response.json();
                photoUrlInput.value = data.url;
                photoPreview.style.backgroundImage = `url('${API_URL}${data.url}')`;
                if (photoPreviewIcon) photoPreviewIcon.style.display = 'none';
            } else {
                const err = await response.json();
                alert(`Error al subir imagen: ${err.detail || 'Ocurrió un error.'}`);
            }
        } catch (err) {
            console.error(err);
            alert('Error de red al intentar subir la imagen.');
        }
    });
    
    const closeShoeModal = () => {
        modalAddShoe.classList.remove('active');
        document.getElementById('form-add-shoe').reset();
        if (skuInput) {
            skuInput.value = '[AUTO-GENERADO]';
            skuInput.disabled = true;
        }
        photoUrlInput.value = '/uploads/default_shoe.png';
        photoPreview.style.backgroundImage = "url('/uploads/default_shoe.png')";
        if (photoPreviewIcon) photoPreviewIcon.style.display = 'block';
    };
    
    document.getElementById('btn-close-shoe-modal').addEventListener('click', closeShoeModal);
    document.getElementById('btn-cancel-shoe').addEventListener('click', closeShoeModal);

    document.getElementById('form-add-shoe').addEventListener('submit', async (e) => {
        e.preventDefault();
        
        let skuVal = '[AUTO-GENERADO]';

        const newProduct = {
            sku: skuVal,
            referencia: document.getElementById('shoe-ref').value,
            nombre: document.getElementById('shoe-name').value.toUpperCase(),
            color: document.getElementById('shoe-color').value.toUpperCase(),
            talla: document.getElementById('shoe-size').value,
            linea: document.getElementById('shoe-gender').value,
            sub_linea: document.getElementById('shoe-brand').value,
            precio_venta: parseFloat(document.getElementById('shoe-price').value),
            costo_promedio: parseFloat(document.getElementById('shoe-cost').value) || 0.0,
            porcentaje_iva: parseFloat(document.getElementById('shoe-iva').value),
            punto_reorden: parseInt(document.getElementById('shoe-reorder').value) || 5,
            imagen: photoUrlInput.value
        };

        try {
            const response = await apiFetch('/productos', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(newProduct)
            });

            if (response.ok) {
                alert('¡Zapato registrado con éxito en la base de datos!');
                closeShoeModal();
                loadProducts();
            } else {
                const data = await response.json();
                alert(`Error: ${data.detail}`);
            }
        } catch (err) {
            alert('Error de conexión.');
        }
    });

    // FILTROS DE CATEGORÍA POS
    const filterBtns = document.querySelectorAll('.filter-btn');
    filterBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            filterBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            
            const filterVal = btn.getAttribute('data-filter');
            if (filterVal === 'all') {
                renderCatalog(products);
            } else {
                const filtered = products.filter(p => p.linea === filterVal);
                renderCatalog(filtered);
            }
        });
    });

    // MODAL REGISTRO CLIENTE
    const modalAddCustomer = document.getElementById('modal-add-customer-overlay');
    document.getElementById('btn-add-customer').addEventListener('click', () => {
        modalAddCustomer.classList.add('active');
    });
    
    const closeCustomerModal = () => {
        modalAddCustomer.classList.remove('active');
        document.getElementById('form-add-customer').reset();
    };
    
    document.getElementById('btn-close-customer-modal').addEventListener('click', closeCustomerModal);
    document.getElementById('btn-cancel-customer').addEventListener('click', closeCustomerModal);

    document.getElementById('form-add-customer').addEventListener('submit', async (e) => {
        e.preventDefault();
        const nit = document.getElementById('customer-nit').value;
        const nombre = document.getElementById('customer-name').value.toUpperCase();
        const telefono = document.getElementById('customer-phone').value;
        const email = document.getElementById('customer-email').value;
        const direccion = document.getElementById('customer-address').value;
        const ciudad = document.getElementById('customer-city').value;

        try {
            const response = await apiFetch('/clientes', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ nit, nombre, telefono, email, direccion, ciudad })
            });

            if (response.ok) {
                alert('Cliente registrado con éxito.');
                closeCustomerModal();
                loadCustomers();
            } else {
                const data = await response.json();
                alert(`Error: ${data.detail}`);
            }
        } catch (err) {
            alert('Error de conexión.');
        }
    });

    // MODAL REGISTRO PROVEEDOR
    const modalAddSupplier = document.getElementById('modal-add-supplier-overlay');
    document.getElementById('btn-add-supplier').addEventListener('click', () => {
        modalAddSupplier.classList.add('active');
    });
    
    const closeSupplierModal = () => {
        modalAddSupplier.classList.remove('active');
        document.getElementById('form-add-supplier').reset();
    };
    
    document.getElementById('btn-close-supplier-modal').addEventListener('click', closeSupplierModal);
    document.getElementById('btn-cancel-supplier').addEventListener('click', closeSupplierModal);

    document.getElementById('form-add-supplier').addEventListener('submit', async (e) => {
        e.preventDefault();
        const nit = document.getElementById('supplier-nit').value;
        const razon_social = document.getElementById('supplier-name').value.toUpperCase();
        const telefono = document.getElementById('supplier-phone').value;
        const email = document.getElementById('supplier-email').value;
        const direccion = document.getElementById('supplier-address').value;
        const ciudad = document.getElementById('supplier-city').value;
        const lead_time_dias = parseInt(document.getElementById('supplier-leadtime').value) || 3;

        try {
            const response = await apiFetch('/proveedores', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ nit, razon_social, telefono, email, direccion, ciudad, lead_time_dias })
            });

            if (response.ok) {
                alert('Proveedor registrado con éxito.');
                closeSupplierModal();
                loadSuppliers();
            } else {
                const data = await response.json();
                alert(`Error: ${data.detail}`);
            }
        } catch (err) {
            alert('Error de conexión.');
        }
    });

    // POS CHECKOUT & PAYMENT MODAL
    const modalCheckout = document.getElementById('modal-checkout-overlay');
    const inputReceived = document.getElementById('checkout-received');
    const inputAbono = document.getElementById('checkout-abono');
    const receivedGroup = document.getElementById('received-group');
    const abonoGroup = document.getElementById('abono-group');
    
    document.getElementById('btn-checkout').addEventListener('click', () => {
        if (cart.length === 0) return;
        
        let totalVal = 0;
        cart.forEach(it => totalVal += it.precio * it.qty);
        
        document.getElementById('checkout-total-value').innerText = `$ ${totalVal.toLocaleString(undefined, {minimumFractionDigits: 2})}`;
        document.getElementById('checkout-change-value').innerText = `$ 0.00`;
        
        // Reset a efectivo por defecto
        selectedPaymentMethod = 'EFECTIVO';
        const payBtns = document.querySelectorAll('.pay-method-btn');
        payBtns.forEach(b => {
            if (b.getAttribute('data-method') === 'EFECTIVO') b.classList.add('active');
            else b.classList.remove('active');
        });
        
        receivedGroup.style.display = 'block';
        abonoGroup.style.display = 'none';
        inputReceived.value = '';
        inputAbono.value = '';
        
        modalCheckout.classList.add('active');
        inputReceived.focus();
    });

    document.getElementById('btn-close-checkout-modal').addEventListener('click', () => modalCheckout.classList.remove('active'));
    document.getElementById('btn-cancel-checkout').addEventListener('click', () => modalCheckout.classList.remove('active'));

    // Calcular cambio en efectivo al escribir
    inputReceived.addEventListener('input', () => {
        let totalVal = 0;
        cart.forEach(it => totalVal += it.precio * it.qty);
        
        const rec = parseFloat(inputReceived.value) || 0;
        const change = rec - totalVal;
        
        document.getElementById('checkout-change-value').innerText = `$ ${change > 0 ? change.toLocaleString(undefined, {minimumFractionDigits: 2}) : '0.00'}`;
    });

    // Métodos de pago
    const payBtns = document.querySelectorAll('.pay-method-btn');
    payBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            payBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            selectedPaymentMethod = btn.getAttribute('data-method');
            
            let totalVal = 0;
            cart.forEach(it => totalVal += it.precio * it.qty);
            
            if (selectedPaymentMethod === 'EFECTIVO') {
                receivedGroup.style.display = 'block';
                abonoGroup.style.display = 'none';
                inputReceived.value = '';
                inputReceived.focus();
                document.getElementById('checkout-change-value').innerText = `$ 0.00`;
            } else if (selectedPaymentMethod === 'PARCIAL') {
                receivedGroup.style.display = 'none';
                abonoGroup.style.display = 'block';
                inputAbono.value = '';
                inputAbono.focus();
                document.getElementById('checkout-change-value').innerText = `$ 0.00`;
            } else {
                receivedGroup.style.display = 'none';
                abonoGroup.style.display = 'none';
                document.getElementById('checkout-change-value').innerText = `$ 0.00`;
            }
        });
    });

    // Confirmar pago de venta
    document.getElementById('btn-confirm-payment').addEventListener('click', async () => {
        let totalVal = 0;
        cart.forEach(it => totalVal += it.precio * it.qty);
        
        let abono_inicial = 0;
        if (selectedPaymentMethod === 'EFECTIVO') {
            const received = parseFloat(inputReceived.value) || 0;
            if (received < totalVal) {
                alert('El dinero recibido es menor que el total de la factura.');
                return;
            }
        } else if (selectedPaymentMethod === 'PARCIAL') {
            abono_inicial = parseFloat(inputAbono.value) || 0;
            if (abono_inicial <= 0) {
                alert('Ingrese el monto de abono inicial.');
                return;
            }
            if (abono_inicial >= totalVal) {
                alert('El abono inicial no puede ser mayor o igual al total (use Pago Contado).');
                return;
            }
        }

        const itemsToSend = cart.map(it => ({
            id_producto: it.id,
            cantidad: it.qty,
            precio_venta_unitario: it.precio,
            porcentaje_iva: it.iva_porc,
            color: it.color,
            talla: it.talla
        }));

        const userObj = JSON.parse(localStorage.getItem('apishoes_user') || '{}');

        const salePayload = {
            id_cliente: parseInt(document.getElementById('cart-customer').value) || 1,
            id_usuario_vende: userObj.id || 1,
            medio_pago: selectedPaymentMethod,
            abono_inicial: abono_inicial,
            items: itemsToSend,
            observaciones: `VENTA POS WEB - ${selectedPaymentMethod}`
        };

        try {
            const response = await apiFetch('/ventas', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(salePayload)
            });

            if (response.ok) {
                showThermalTicket(salePayload, totalVal);
                cart = [];
                renderCart();
                modalCheckout.classList.remove('active');
            } else {
                const err = await response.json();
                alert(`Error al registrar venta: ${err.detail}`);
            }
        } catch (e) {
            alert('Error de red al procesar venta.');
        }
    });

    // Cerrar ticket
    document.getElementById('btn-close-ticket-modal').addEventListener('click', () => {
        document.getElementById('modal-ticket-overlay').classList.remove('active');
        initApp();
    });
    document.getElementById('btn-print-ok').addEventListener('click', () => {
        document.getElementById('modal-ticket-overlay').classList.remove('active');
        initApp();
    });
}

// SIMULADOR DE TICKET TÉRMICO POS (ESC/POS)
function showThermalTicket(salePayload, totalVal) {
    const modal = document.getElementById('modal-ticket-overlay');
    const textContainer = document.getElementById('ticket-text');
    
    let totalBruto = 0;
    let totalIva = 0;
    let itemsLines = "";

    cart.forEach(it => {
        const itemTotal = it.precio * it.qty;
        const ivaValue = itemTotal - (itemTotal / (1 + it.iva_porc / 100));
        const brutoValue = itemTotal - ivaValue;
        
        totalBruto += brutoValue;
        totalIva += ivaValue;
        
        const line = `${it.nombre.substring(0, 18).padEnd(18)} T:${it.talla.padEnd(2)} ${it.qty.toString().padStart(2)}x$${(it.precio/1000).toFixed(0)}k  $${(itemTotal/1000).toFixed(0)}k\n`;
        itemsLines += line;
    });

    const receivedVal = selectedPaymentMethod === 'EFECTIVO' ? (parseFloat(document.getElementById('checkout-received').value) || totalVal) : totalVal;
    const changeVal = selectedPaymentMethod === 'EFECTIVO' ? (receivedVal - totalVal) : 0;
    
    const customerSelect = document.getElementById('cart-customer');
    const customerText = customerSelect.options[customerSelect.selectedIndex]?.text || 'CONSUMIDOR FINAL';
    const userObj = JSON.parse(localStorage.getItem('apishoes_user') || '{}');
    const dateStr = new Date().toLocaleString('es-CO');

    let extraFinInfo = "";
    if (selectedPaymentMethod === 'CREDITO') {
        extraFinInfo = `ESTADO DE PAGO: DEUDA CARTERA\nSaldo Pendiente:  $ ${totalVal.toLocaleString(undefined, {minimumFractionDigits: 2})}\n`;
    } else if (selectedPaymentMethod === 'PARCIAL') {
        const abono = salePayload.abono_inicial;
        const restante = totalVal - abono;
        extraFinInfo = `ESTADO DE PAGO: CREDITO PARCIAL\nAbono Inicial:   $ ${abono.toLocaleString(undefined, {minimumFractionDigits: 2})}\nSaldo Pendiente:  $ ${restante.toLocaleString(undefined, {minimumFractionDigits: 2})}\n`;
    }

    const ticket = `
================================
          JFStore ERP           
    EL REY DEL CALZADO SAS      
      NIT: 901.888.777-1        
   Sede Principal - Bogotá D.C  
================================
Factura POS: POS-00234
Fecha: ${dateStr}
Cajero: ${userObj.nombre || 'CAJERO'}
Cliente: ${customerText}
--------------------------------
PRODUCTO           CANT.    SUB 
--------------------------------
${itemsLines}--------------------------------
Subtotal Bruto:   $ ${totalBruto.toLocaleString(undefined, {minimumFractionDigits: 2})}
IVA (19%):        $ ${totalIva.toLocaleString(undefined, {minimumFractionDigits: 2})}
--------------------------------
TOTAL A PAGAR:    $ ${totalVal.toLocaleString(undefined, {minimumFractionDigits: 2})}
Recibido:         $ ${receivedVal.toLocaleString(undefined, {minimumFractionDigits: 2})}
Cambio:           $ ${changeVal > 0 ? changeVal.toLocaleString(undefined, {minimumFractionDigits: 2}) : '$ 0.00'}
--------------------------------
${extraFinInfo}--------------------------------
      Metodo de Pago: ${selectedPaymentMethod}
  Autorizado por la DIAN segun 
  Resolucion No. 187600000001  
   ¡Gracias por su compra!      
================================
    `;

    textContainer.innerText = ticket;
    modal.classList.add('active');
}

// FUNCIONES PARA DESACTIVAR MAESTROS (SOLO ADMIN)
window.desactivarProducto = async (id) => {
    if (confirm('¿Está seguro de que desea desactivar este producto del inventario?')) {
        try {
            const response = await apiFetch(`/productos/${id}`, {
                method: 'DELETE'
            });
            if (response.ok) {
                alert('Producto desactivado correctamente.');
                loadProducts();
            } else {
                const err = await response.json();
                alert(`Error: ${err.detail}`);
            }
        } catch (e) {
            alert('Error de conexión.');
        }
    }
};

window.desactivarProveedor = async (id) => {
    if (confirm('¿Está seguro de que desea desactivar este proveedor?')) {
        try {
            const response = await apiFetch(`/proveedores/${id}`, {
                method: 'DELETE'
            });
            if (response.ok) {
                alert('Proveedor desactivado correctamente.');
                loadSuppliers();
            } else {
                const err = await response.json();
                alert(`Error: ${err.detail}`);
            }
        } catch (e) {
            alert('Error de conexión.');
        }
    }
};

window.desactivarCliente = async (id) => {
    if (confirm('¿Está seguro de que desea desactivar este cliente?')) {
        try {
            const response = await apiFetch(`/clientes/${id}`, {
                method: 'DELETE'
            });
            if (response.ok) {
                alert('Cliente desactivado correctamente.');
                loadCustomers();
            } else {
                const err = await response.json();
                alert(`Error: ${err.detail}`);
            }
        } catch (e) {
            alert('Error de conexión.');
        }
    }
};

// =====================================================================
// ERP ADICIONALES: AJUSTES, COMPRAS, USUARIOS Y REPORTES
// =====================================================================

// --- AJUSTES DE INVENTARIO ---
async function loadAdjustments() {
    try {
        const response = await apiFetch('/inventario/ajustes');
        if (response.ok) {
            const adjustments = await response.json();
            renderAdjustmentsTable(adjustments);
        }
    } catch (e) {
        console.error('Error al cargar ajustes:', e);
    }
}

function renderAdjustmentsTable(adjustments) {
    const tbody = document.getElementById('adjustments-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    if (adjustments.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align: center;">No hay ajustes registrados.</td></tr>';
        return;
    }
    
    adjustments.forEach(adj => {
        const tr = document.createElement('tr');
        const totalFormatted = adj.total_neto ? `$ ${adj.total_neto.toLocaleString()}` : (adj.total_ajustado ? `$ ${adj.total_ajustado.toLocaleString()}` : '$ 0.00');
        tr.innerHTML = `
            <td><strong>ADJ-${adj.id}</strong></td>
            <td>${new Date(adj.fecha).toLocaleString()}</td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${adj.motivo}</span></td>
            <td><span class="badge ${adj.tipo_movimiento === 'ENTRADA' ? '' : 'low-stock'}">${adj.tipo_movimiento}</span></td>
            <td>Bodega Principal</td>
            <td>${adj.usuario_nombre || 'ADMIN'}</td>
            <td><strong>${totalFormatted}</strong></td>
        `;
        tbody.appendChild(tr);
    });
}

function populateAdjustmentProducts() {
    const select = document.getElementById('adj-item-prod');
    if (!select) return;
    select.innerHTML = '';
    products.forEach(p => {
        const option = document.createElement('option');
        option.value = p.id;
        option.innerText = `[${p.sku}] ${p.nombre} (Talla: ${p.talla}, Color: ${p.color})`;
        select.appendChild(option);
    });
}

function renderAdjLines() {
    const tbody = document.getElementById('adj-lines-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    adjLines.forEach((line, index) => {
        const tr = document.createElement('tr');
        const prod = products.find(p => p.id === line.id_producto);
        const prodName = prod ? prod.nombre : `Producto ID ${line.id_producto}`;
        const total = line.cantidad * line.costo_unitario;
        tr.innerHTML = `
            <td>${prodName}</td>
            <td>${line.cantidad}</td>
            <td>$ ${line.costo_unitario.toLocaleString()}</td>
            <td>$ ${total.toLocaleString()}</td>
            <td>
                <button type="button" class="action-btn-danger" onclick="removeAdjLine(${index})" style="padding: 2px 6px; font-size: 11px; margin: 0; background: var(--danger-gradient);">
                    <i class="fa-solid fa-trash-can"></i>
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

window.removeAdjLine = (index) => {
    adjLines.splice(index, 1);
    renderAdjLines();
};

document.getElementById('btn-adj-add-line').addEventListener('click', () => {
    const select = document.getElementById('adj-item-prod');
    const qtyInput = document.getElementById('adj-item-qty');
    const costInput = document.getElementById('adj-item-cost');
    
    const id_producto = parseInt(select.value);
    const cantidad = parseFloat(qtyInput.value) || 0;
    const costo_unitario = parseFloat(costInput.value) || 0;
    
    if (!id_producto) {
        alert('Seleccione un producto.');
        return;
    }
    if (cantidad <= 0) {
        alert('La cantidad debe ser mayor a cero.');
        return;
    }
    
    const existIdx = adjLines.findIndex(l => l.id_producto === id_producto);
    if (existIdx > -1) {
        adjLines[existIdx].cantidad += cantidad;
    } else {
        adjLines.push({ id_producto, cantidad, costo_unitario });
    }
    
    renderAdjLines();
    qtyInput.value = 1;
    costInput.value = 0;
});

document.getElementById('btn-add-adjustment').addEventListener('click', () => {
    adjLines = [];
    renderAdjLines();
    populateAdjustmentProducts();
    document.getElementById('form-add-adjustment').reset();
    document.getElementById('modal-add-adjustment-overlay').classList.add('active');
});

const closeAdjustmentModal = () => {
    document.getElementById('modal-add-adjustment-overlay').classList.remove('active');
};
document.getElementById('btn-close-adjustment-modal').addEventListener('click', closeAdjustmentModal);
document.getElementById('btn-cancel-adjustment').addEventListener('click', closeAdjustmentModal);

document.getElementById('form-add-adjustment').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (adjLines.length === 0) {
        alert('Debe agregar al menos un ítem al ajuste.');
        return;
    }
    
    const payload = {
        motivo: document.getElementById('adj-reason').value,
        tipo_movimiento: document.getElementById('adj-type').value,
        id_bodega: 1,
        observaciones: document.getElementById('adj-obs').value,
        items: adjLines
    };
    
    try {
        const response = await apiFetch('/inventario/ajustes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        
        if (response.ok) {
            alert('Ajuste de inventario procesado correctamente.');
            closeAdjustmentModal();
            adjLines = [];
            loadAdjustments();
            loadProducts();
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        alert('Error de conexión.');
    }
});


// --- COMPRAS (ÓRDENES DE COMPRA & ENTRADAS DE ALMACÉN) ---
async function loadPurchases() {
    await loadPurchaseOrders();
    await loadStockEntries();
}

async function loadPurchaseOrders() {
    try {
        const response = await apiFetch('/compras/ordenes');
        if (response.ok) {
            const orders = await response.json();
            renderOrdersTable(orders);
        }
    } catch (e) {
        console.error('Error al cargar órdenes de compra:', e);
    }
}

function renderOrdersTable(orders) {
    const tbody = document.getElementById('orders-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    if (orders.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align: center;">No hay órdenes de compra registradas.</td></tr>';
        return;
    }
    
    orders.forEach(po => {
        const tr = document.createElement('tr');
        
        let actions = '';
        if (po.estado === 'POR APROBACION') {
            actions = `
                <button class="action-btn-primary" onclick="aprobarOC(${po.id})" style="padding: 2px 6px; font-size: 11px; background: #10b981; margin-right: 5px;">Aprobar</button>
                <button class="action-btn-danger" onclick="anularOC(${po.id})" style="padding: 2px 6px; font-size: 11px; margin: 0; background: var(--danger-gradient);">Anular</button>
            `;
        } else if (po.estado === 'APROBADA') {
            actions = `
                <button class="action-btn-primary" onclick="recibirOC(${po.id})" style="padding: 2px 6px; font-size: 11px; background: var(--secondary-gradient); margin: 0;">Recibir</button>
            `;
        } else {
            actions = '-';
        }
        
        tr.innerHTML = `
            <td><strong>OC-${po.id}</strong></td>
            <td>${po.proveedor}</td>
            <td>${new Date(po.fecha_orden).toLocaleDateString()}</td>
            <td>${po.fecha_entrega ? new Date(po.fecha_entrega).toLocaleDateString() : '-'}</td>
            <td><strong>$ ${po.total_neto.toLocaleString()}</strong></td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${po.estado}</span></td>
            <td>${actions}</td>
        `;
        tbody.appendChild(tr);
    });
}

async function loadStockEntries() {
    try {
        const response = await apiFetch('/compras/entradas');
        if (response.ok) {
            const entries = await response.json();
            renderEntriesTable(entries);
        }
    } catch (e) {
        console.error('Error al cargar entradas de almacén:', e);
    }
}

function renderEntriesTable(entries) {
    const tbody = document.getElementById('entries-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    if (entries.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align: center;">No hay entradas de almacén registradas.</td></tr>';
        return;
    }
    
    entries.forEach(ent => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><strong>ENT-${ent.id}</strong></td>
            <td>${ent.id_orden_compra ? `OC-${ent.id_orden_compra}` : 'Directa'}</td>
            <td>${new Date(ent.fecha_entrada).toLocaleString()}</td>
            <td>${ent.numero_factura_prov}</td>
            <td><strong>$ ${ent.total_neto.toLocaleString()}</strong></td>
            <td>${ent.usuario_recibe}</td>
        `;
        tbody.appendChild(tr);
    });
}

window.aprobarOC = async (id) => {
    if (confirm(`¿Está seguro de que desea APROBAR la orden de compra OC-${id}?`)) {
        try {
            const response = await apiFetch(`/compras/ordenes/${id}/aprobar`, { method: 'POST' });
            if (response.ok) {
                alert('Orden de compra aprobada exitosamente.');
                loadPurchases();
            } else {
                const err = await response.json();
                alert(`Error: ${err.detail}`);
            }
        } catch (e) {
            alert('Error de conexión.');
        }
    }
};

window.anularOC = async (id) => {
    if (confirm(`¿Está seguro de que desea ANULAR la orden de compra OC-${id}?`)) {
        try {
            const response = await apiFetch(`/compras/ordenes/${id}/anular`, { method: 'POST' });
            if (response.ok) {
                alert('Orden de compra anulada.');
                loadPurchases();
            } else {
                const err = await response.json();
                alert(`Error: ${err.detail}`);
            }
        } catch (e) {
            alert('Error de conexión.');
        }
    }
};

// Toggles de Compras/Entradas
document.getElementById('btn-show-orders').addEventListener('click', () => {
    document.getElementById('btn-show-orders').classList.add('active');
    document.getElementById('btn-show-entries').classList.remove('active');
    document.getElementById('view-compras-orders').style.display = 'block';
    document.getElementById('view-compras-entries').style.display = 'none';
});

document.getElementById('btn-show-entries').addEventListener('click', () => {
    document.getElementById('btn-show-entries').classList.add('active');
    document.getElementById('btn-show-orders').classList.remove('active');
    document.getElementById('view-compras-entries').style.display = 'block';
    document.getElementById('view-compras-orders').style.display = 'none';
});

// Modal OC Handlers
async function populatePOSuppliers() {
    const select = document.getElementById('po-supplier');
    if (!select) return;
    select.innerHTML = '';
    
    try {
        const response = await apiFetch('/proveedores');
        if (response.ok) {
            const suppliers = await response.json();
            suppliers.forEach(s => {
                const option = document.createElement('option');
                option.value = s.id;
                option.innerText = s.razon_social;
                select.appendChild(option);
            });
        }
    } catch (e) {
        console.error('Error al poblar proveedores:', e);
    }
}

function populatePOProducts() {
    const select = document.getElementById('po-item-prod');
    if (!select) return;
    select.innerHTML = '';
    products.forEach(p => {
        const option = document.createElement('option');
        option.value = p.id;
        option.innerText = `[${p.sku}] ${p.nombre} (Talla: ${p.talla})`;
        select.appendChild(option);
    });
}

function renderPOLines() {
    const tbody = document.getElementById('po-lines-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    poLines.forEach((line, index) => {
        const tr = document.createElement('tr');
        const prod = products.find(p => p.id === line.id_producto);
        const prodName = prod ? prod.nombre : `Producto ID ${line.id_producto}`;
        const total = line.cantidad * line.precio_unitario;
        tr.innerHTML = `
            <td>${prodName}</td>
            <td>${line.cantidad}</td>
            <td>$ ${line.precio_unitario.toLocaleString()}</td>
            <td>$ ${total.toLocaleString()}</td>
            <td>
                <button type="button" class="action-btn-danger" onclick="removePOLine(${index})" style="padding: 2px 6px; font-size: 11px; margin: 0; background: var(--danger-gradient);">
                    <i class="fa-solid fa-trash-can"></i>
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

window.removePOLine = (index) => {
    poLines.splice(index, 1);
    renderPOLines();
};

document.getElementById('btn-po-add-line').addEventListener('click', () => {
    const select = document.getElementById('po-item-prod');
    const qtyInput = document.getElementById('po-item-qty');
    const costInput = document.getElementById('po-item-cost');
    
    const id_producto = parseInt(select.value);
    const cantidad = parseFloat(qtyInput.value) || 0;
    const precio_unitario = parseFloat(costInput.value) || 0;
    
    if (!id_producto) {
        alert('Seleccione un producto.');
        return;
    }
    if (cantidad <= 0) {
        alert('La cantidad debe ser mayor a cero.');
        return;
    }
    
    const existIdx = poLines.findIndex(l => l.id_producto === id_producto);
    if (existIdx > -1) {
        poLines[existIdx].cantidad += cantidad;
    } else {
        poLines.push({ id_producto, cantidad, precio_unitario });
    }
    
    renderPOLines();
    qtyInput.value = 10;
    costInput.value = 0;
});

document.getElementById('btn-add-po').addEventListener('click', () => {
    poLines = [];
    renderPOLines();
    populatePOSuppliers();
    populatePOProducts();
    document.getElementById('form-add-po').reset();
    
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    document.getElementById('po-delivery-date').value = tomorrow.toISOString().split('T')[0];
    
    document.getElementById('modal-add-po-overlay').classList.add('active');
});

const closePOModal = () => {
    document.getElementById('modal-add-po-overlay').classList.remove('active');
};
document.getElementById('btn-close-po-modal').addEventListener('click', closePOModal);
document.getElementById('btn-cancel-po').addEventListener('click', closePOModal);

document.getElementById('form-add-po').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (poLines.length === 0) {
        alert('Debe agregar al menos un ítem a la orden de compra.');
        return;
    }
    
    const payload = {
        id_proveedor: parseInt(document.getElementById('po-supplier').value),
        fecha_entrega: document.getElementById('po-delivery-date').value,
        observaciones: document.getElementById('po-obs').value,
        condicion_pago: document.getElementById('po-payment-cond').value,
        items: poLines
    };
    
    try {
        const response = await apiFetch('/compras/ordenes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        
        if (response.ok) {
            alert('Orden de compra creada exitosamente.');
            closePOModal();
            poLines = [];
            loadPurchases();
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        alert('Error de conexión.');
    }
});


// Modal Entrada Almacén Handlers
async function populateEntryPOReferences() {
    const select = document.getElementById('entry-po-ref');
    if (!select) return;
    select.innerHTML = '<option value="">-- Entrada Directa (Sin OC) --</option>';
    
    try {
        const response = await apiFetch('/compras/ordenes');
        if (response.ok) {
            const orders = await response.json();
            const approved = orders.filter(o => o.estado === 'APROBADA');
            approved.forEach(o => {
                const option = document.createElement('option');
                option.value = o.id;
                option.innerText = `OC-${o.id} - Prov: ${o.proveedor}`;
                select.appendChild(option);
            });
        }
    } catch (e) {
        console.error('Error al poblar referencias OC:', e);
    }
}

function populateEntryProducts() {
    const select = document.getElementById('entry-item-prod');
    if (!select) return;
    select.innerHTML = '';
    products.forEach(p => {
        const option = document.createElement('option');
        option.value = p.id;
        option.innerText = `[${p.sku}] ${p.nombre} (Talla: ${p.talla})`;
        select.appendChild(option);
    });
}

function renderEntryLines() {
    const tbody = document.getElementById('entry-lines-table-body');
    const isPoBound = !!document.getElementById('entry-po-ref').value;
    if (!tbody) return;
    tbody.innerHTML = '';
    
    entryLines.forEach((line, index) => {
        const tr = document.createElement('tr');
        const prod = products.find(p => p.id === line.id_producto);
        const prodName = prod ? prod.nombre : `Producto ID ${line.id_producto}`;
        const total = line.cantidad_recibida * line.precio_entrada;
        
        let actionCol = '';
        if (!isPoBound) {
            actionCol = `
                <td>
                    <button type="button" class="action-btn-danger" onclick="removeEntryLine(${index})" style="padding: 2px 6px; font-size: 11px; margin: 0; background: var(--danger-gradient);">
                        <i class="fa-solid fa-trash-can"></i>
                    </button>
                </td>
            `;
        } else {
            actionCol = '<td>-</td>';
        }
        
        tr.innerHTML = `
            <td>${prodName}</td>
            <td>${line.cantidad_recibida}</td>
            <td>$ ${line.precio_entrada.toLocaleString()}</td>
            <td>$ ${total.toLocaleString()}</td>
            ${actionCol}
        `;
        tbody.appendChild(tr);
    });
}

window.removeEntryLine = (index) => {
    entryLines.splice(index, 1);
    renderEntryLines();
};

document.getElementById('entry-po-ref').addEventListener('change', async (e) => {
    const poId = e.target.value;
    const lineSection = document.getElementById('entry-add-line-section');
    const actionHeader = document.getElementById('entry-col-action');
    
    if (!poId) {
        entryLines = [];
        renderEntryLines();
        if (lineSection) lineSection.style.display = 'block';
        if (actionHeader) actionHeader.style.display = '';
        return;
    }
    
    try {
        const response = await apiFetch(`/compras/ordenes/${poId}`);
        if (response.ok) {
            const data = await response.json();
            entryLines = data.items.map(it => {
                const prod = products.find(p => p.sku === it.sku);
                return {
                    id_producto: prod ? prod.id : 0,
                    cantidad_recibida: it.cantidad,
                    precio_entrada: it.precio_unitario
                };
            }).filter(it => it.id_producto > 0);
            
            renderEntryLines();
            if (lineSection) lineSection.style.display = 'none';
            if (actionHeader) actionHeader.style.display = 'none';
        }
    } catch (err) {
        alert('Error al cargar detalle de la orden de compra.');
    }
});

document.getElementById('btn-entry-add-line').addEventListener('click', () => {
    const select = document.getElementById('entry-item-prod');
    const qtyInput = document.getElementById('entry-item-qty');
    const costInput = document.getElementById('entry-item-cost');
    
    const id_producto = parseInt(select.value);
    const cantidad_recibida = parseFloat(qtyInput.value) || 0;
    const precio_entrada = parseFloat(costInput.value) || 0;
    
    if (!id_producto) {
        alert('Seleccione un producto.');
        return;
    }
    if (cantidad_recibida <= 0) {
        alert('La cantidad debe ser mayor a cero.');
        return;
    }
    
    const existIdx = entryLines.findIndex(l => l.id_producto === id_producto);
    if (existIdx > -1) {
        entryLines[existIdx].cantidad_recibida += cantidad_recibida;
    } else {
        entryLines.push({ id_producto, cantidad_recibida, precio_entrada });
    }
    
    renderEntryLines();
    qtyInput.value = 1;
    costInput.value = 0;
});

document.getElementById('btn-add-entry').addEventListener('click', () => {
    entryLines = [];
    renderEntryLines();
    populateEntryPOReferences();
    populateEntryProducts();
    document.getElementById('form-add-entry').reset();
    
    const lineSection = document.getElementById('entry-add-line-section');
    if (lineSection) lineSection.style.display = 'block';
    
    document.getElementById('modal-add-entry-overlay').classList.add('active');
});

const closeEntryModal = () => {
    document.getElementById('modal-add-entry-overlay').classList.remove('active');
};
document.getElementById('btn-close-entry-modal').addEventListener('click', closeEntryModal);
document.getElementById('btn-cancel-entry').addEventListener('click', closeEntryModal);

document.getElementById('form-add-entry').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (entryLines.length === 0) {
        alert('Debe agregar al menos un ítem recibido.');
        return;
    }
    
    const poVal = document.getElementById('entry-po-ref').value;
    const payload = {
        id_orden_compra: poVal ? parseInt(poVal) : null,
        numero_factura_prov: document.getElementById('entry-invoice-num').value,
        observaciones: document.getElementById('entry-obs').value,
        items: entryLines
    };
    
    try {
        const response = await apiFetch('/compras/entradas', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        
        if (response.ok) {
            alert('Recepción de almacén ingresada correctamente. Stock actualizado.');
            closeEntryModal();
            entryLines = [];
            loadPurchases();
            loadProducts();
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        alert('Error de conexión.');
    }
});

window.recibirOC = async (poId) => {
    entryLines = [];
    renderEntryLines();
    await populateEntryPOReferences();
    populateEntryProducts();
    document.getElementById('form-add-entry').reset();
    
    const poSelect = document.getElementById('entry-po-ref');
    poSelect.value = poId;
    
    const event = new Event('change');
    poSelect.dispatchEvent(event);
    
    document.getElementById('modal-add-entry-overlay').classList.add('active');
};


// --- GESTIÓN DE USUARIOS & ASESORES ---
async function loadUsers() {
    try {
        const response = await apiFetch('/usuarios');
        if (response.ok) {
            const users = await response.json();
            renderUsersTable(users);
        }
    } catch (e) {
        console.error('Error al cargar asesores:', e);
    }
}

function renderUsersTable(users) {
    const tbody = document.getElementById('users-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    users.forEach(u => {
        const tr = document.createElement('tr');
        
        const deleteButton = u.id === 1 ? '' : `
            <button class="action-btn-danger" onclick="desactivarUsuario(${u.id})" title="Desactivar Usuario" style="margin: 0; background: var(--danger-gradient);">
                <i class="fa-solid fa-trash-can"></i>
            </button>
        `;
        
        tr.innerHTML = `
            <td>${u.id}</td>
            <td><strong>${u.username}</strong></td>
            <td>${u.nombre}</td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${u.rol}</span></td>
            <td><span class="badge">${u.activo ? 'ACTIVO' : 'INACTIVO'}</span></td>
            <td class="admin-only-col">
                ${deleteButton}
            </td>
        `;
        tbody.appendChild(tr);
    });
    
    applyTableRBAC();
}

window.desactivarUsuario = async (id) => {
    if (confirm('¿Está seguro de que desea desactivar este usuario asesor?')) {
        try {
            const response = await apiFetch(`/usuarios/${id}`, { method: 'DELETE' });
            if (response.ok) {
                alert('Usuario desactivado correctamente.');
                loadUsers();
            } else {
                const err = await response.json();
                alert(`Error: ${err.detail}`);
            }
        } catch (e) {
            alert('Error de conexión.');
        }
    }
};

document.getElementById('btn-add-user').addEventListener('click', () => {
    document.getElementById('form-add-user-inner').reset();
    document.getElementById('modal-add-user-overlay').classList.add('active');
});

const closeUserModal = () => {
    document.getElementById('modal-add-user-overlay').classList.remove('active');
};
document.getElementById('btn-close-user-modal').addEventListener('click', closeUserModal);
document.getElementById('btn-cancel-user').addEventListener('click', closeUserModal);

document.getElementById('form-add-user-inner').addEventListener('submit', async (e) => {
    e.preventDefault();
    const username = document.getElementById('user-username').value;
    const password = document.getElementById('user-password').value;
    const nombre = document.getElementById('user-fullname').value;
    const rol = document.getElementById('user-role').value;
    
    if (password.length < 4) {
        alert('La contraseña debe tener al menos 4 caracteres.');
        return;
    }
    
    try {
        const response = await apiFetch('/usuarios', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password, nombre, rol })
        });
        
        if (response.ok) {
            alert('Usuario asesor registrado con éxito.');
            closeUserModal();
            loadUsers();
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        alert('Error de conexión.');
    }
});


// --- REPORTES DETALLADOS POR ASESOR ---
async function loadAsesoresReport() {
    try {
        const response = await apiFetch('/reportes/asesores');
        if (response.ok) {
            const data = await response.json();
            const tbody = document.getElementById('report-asesores-table-body');
            if (!tbody) return;
            tbody.innerHTML = '';
            
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="3" style="text-align: center;">Sin registros de ventas por asesor.</td></tr>';
                return;
            }
            
            data.forEach(item => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${item.asesor}</strong></td>
                    <td>${item.transacciones}</td>
                    <td><strong>$ ${item.total_ventas.toLocaleString()}</strong></td>
                `;
                tbody.appendChild(tr);
            });
        }
    } catch (e) {
        console.error('Error al cargar reporte de asesores:', e);
    }
}

async function loadVentasRecientes() {
    try {
        const response = await apiFetch('/ventas');
        if (response.ok) {
            const data = await response.json();
            const tbody = document.getElementById('report-ventas-recientes-table-body');
            if (!tbody) return;
            tbody.innerHTML = '';
            
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="4" style="text-align: center;">Sin transacciones recientes.</td></tr>';
                return;
            }
            
            const recent = data.slice(0, 10);
            recent.forEach(sale => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${sale.prefijo}-${sale.numero}</strong></td>
                    <td>${new Date(sale.fecha).toLocaleString()}</td>
                    <td><strong>$ ${sale.total.toLocaleString()}</strong></td>
                    <td>${sale.asesor}</td>
                `;
                tbody.appendChild(tr);
            });
        }
    } catch (e) {
        console.error('Error al cargar últimas ventas:', e);
    }
}
