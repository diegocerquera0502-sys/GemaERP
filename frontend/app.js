
// =========================================================
// FORZAR MAYÚSCULAS EN TODOS LOS INPUTS (Requerimiento UX)
// =========================================================
document.addEventListener('input', function (e) {
    // Solo aplicar a inputs de texto y textareas (ignorar passwords ocultos o revelados, emails, numbers)
    const isTextOrSearch = e.target.tagName === 'INPUT' && (e.target.type === 'text' || e.target.type === 'search');
    const isTextArea = e.target.tagName === 'TEXTAREA';
    const isPasswordField = e.target.id && (e.target.id.includes('password') || e.target.id.includes('clave'));
    const preserveCase = e.target.hasAttribute('data-preserve-case');
    
    if ((isTextOrSearch || isTextArea) && !isPasswordField && !preserveCase) {
        const start = e.target.selectionStart;
        const end = e.target.selectionEnd;
        e.target.value = e.target.value.toUpperCase();
        // Restaurar cursor para no interrumpir la escritura
        if (e.target.type !== 'number' && e.target.type !== 'email') {
            try {
                e.target.setSelectionRange(start, end);
            } catch(err) {}
        }
    }
});

// =====================================================================
// LÓGICA DE CLIENTE WEB - GemaERP
// Conexión con FastAPI Backend (http://127.0.0.1:8001)
// =====================================================================

const API_URL = 'http://127.0.0.1:8001';
let matrixProducts = [];
let editingRecipeId = null;
let allSuppliers = [];

// IndexedDB Wrapper
const dbName = 'JFS_OfflineDB';
const storeName = 'products';
let dbPromise = null;

function initDB() {
    if (!dbPromise) {
        dbPromise = new Promise((resolve, reject) => {
            const request = indexedDB.open(dbName, 2);
            request.onerror = event => reject('IndexedDB error: ' + event.target.errorCode);
            request.onsuccess = event => resolve(event.target.result);
            request.onupgradeneeded = event => {
                const db = event.target.result;
                if (db.objectStoreNames.contains(storeName)) {
                    db.deleteObjectStore(storeName);
                }
                db.createObjectStore(storeName, { keyPath: 'id' });
            };
        });
    }
    return dbPromise;
}

async function saveProductsToIDB(productsList) {
    const db = await initDB();
    const tx = db.transaction(storeName, 'readwrite');
    const store = tx.objectStore(storeName);
    // Clear old data
    store.clear();
    productsList.forEach(p => store.put(p));
    return new Promise((resolve, reject) => {
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
    });
}

async function getProductsFromIDB() {
    const db = await initDB();
    const tx = db.transaction(storeName, 'readonly');
    const store = tx.objectStore(storeName);
    const request = store.getAll();
    return new Promise((resolve, reject) => {
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
}

function showToast(message, type = 'info') {
    console.log(`[TOAST ${type.toUpperCase()}]: ${message}`);
    let container = document.getElementById('toast-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toast-container';
        container.style.position = 'fixed';
        container.style.bottom = '20px';
        container.style.right = '20px';
        container.style.zIndex = '9999';
        container.style.display = 'flex';
        container.style.flexDirection = 'column';
        container.style.gap = '10px';
        document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.style.padding = '12px 20px';
    toast.style.borderRadius = '8px';
    toast.style.color = '#fff';
    toast.style.fontSize = '14px';
    toast.style.fontWeight = '600';
    toast.style.boxShadow = '0 4px 12px rgba(0,0,0,0.15)';
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(20px)';
    toast.style.transition = 'all 0.3s ease';

    if (type === 'success') toast.style.backgroundColor = 'var(--secondary, #10b981)';
    else if (type === 'error') toast.style.backgroundColor = '#ef4444';
    else toast.style.backgroundColor = 'var(--primary, #8b5cf6)'; // info

    toast.innerText = message;
    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '1';
        toast.style.transform = 'translateY(0)';
    }, 10);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateY(20px)';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

async function syncProductsFromServer() {
    console.log("Iniciando syncProductsFromServer...");
    showToast('Sincronizando catálogo con el servidor...', 'info');
    try {
        const token = localStorage.getItem('gemaerp_token');
        const headers = { 'Authorization': `Bearer ${token}` };
        const response = await fetch(`${API_URL}/productos`, { headers });
        if (!response.ok) throw new Error("Error fetching products");
        const data = await response.json();
        await saveProductsToIDB(data);
        products = data;
        showToast('Catálogo sincronizado exitosamente (Modo Offline listo)', 'success');
        setupMobileWizard();
    } catch (e) {
        console.error("Error en syncProductsFromServer:", e);
        showToast('Error sincronizando. Operando con caché local.', 'error');
    }
}


// VARIABLES DE ESTADO
let products = [];
let cart = [];
let loadedTableOrderId = null;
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
    const token = localStorage.getItem('gemaerp_token');
    return token ? { 'Authorization': `Bearer ${token}` } : {};
}

async function apiFetch(endpoint, options = {}) {
    options.headers = {
        ...options.headers,
        ...getAuthHeaders()
    };
    
    // Si estamos en MODO DEMO, simulamos un fallo de red para que el sistema 
    // recaiga en los datos de prueba (mock) y no intente conectarse al backend real 
    // que rechazaría el token falso y cerraría la sesión.
    if (localStorage.getItem('gemaerp_token') === 'mock_token_demo') {
        throw new Error("Modo Demo Activo - Simulación de desconexión.");
    }
    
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
    localStorage.removeItem('gemaerp_token');
    localStorage.removeItem('gemaerp_user');
    document.getElementById('login-screen').classList.add('active');
    cart = [];
    renderCart();
}

function checkLoginStatus() {
    const token = localStorage.getItem('gemaerp_token');
    const userStr = localStorage.getItem('gemaerp_user');
    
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
            allowed = (tab === 'pos' || tab === 'inventario' || tab === 'recetas');
        } else if (rol === 'AUDITOR') {
            allowed = (tab === 'pos' || tab === 'inventario' || tab === 'reportes' || tab === 'recetas');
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
    const userStr = localStorage.getItem('gemaerp_user');
    if (!userStr) return;
    const user = JSON.parse(userStr);
    
    if (user.rol !== 'ADMIN') {
        const adminOnlyCols = document.querySelectorAll('.admin-only-col');
        adminOnlyCols.forEach(col => {
            col.style.setProperty('display', 'none', 'important');
        });
    }
}

// INICIALIZACIÓN DE DATOS REALES
async function initApp() {
    const options = { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' };
    currentDateEl.innerText = new Date().toLocaleDateString('es-ES', options).toUpperCase();
    
    await cacheMaestrosList(); // Load dynamic masters
    await loadProducts();
                loadInventoryMatrix();
    await loadCustomers();
    
    const userStr = localStorage.getItem('gemaerp_user');
    if (userStr) {
        const user = JSON.parse(userStr);
        if (user.rol === 'ADMIN') {
            await loadSuppliers();
            updateReports();
        }
        cargarEstadoCaja(user.id);
        startKDSLivePolling();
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
            
            if (targetTab === 'pos') {
                const activeSub = document.querySelector('.pos-secondary-tabs .filter-btn.active')?.getAttribute('data-pos-subtab');
                if (activeSub === 'tablet') {
                    loadPedidosTabletTab();
                } else if (activeSub === 'kds') {
                    loadCocinaKDSTab();
                } else if (activeSub === 'clientes') {
                    loadCustomers();
                }
            } else if (targetTab === 'inventario') {
                loadProducts();
                loadInventoryMatrix();
                if (document.getElementById('btn-show-inv-adjustments')?.classList.contains('active')) {
                    loadAdjustments();
                } else if (document.getElementById('btn-show-inv-traslados')?.classList.contains('active')) {
                    loadTrasladosTab();
                }
            } else if (targetTab === 'maestro') {
                const activeSub = document.querySelector('.maestro-tabs .filter-btn.active')?.getAttribute('data-maestro-subtab');
                if (activeSub === 'recetas') {
                    loadRecetasTab();
                } else {
                    loadProducts().then(() => renderMaestroTable());
                }
            } else if (targetTab === 'proveedores') {
                loadSuppliers();
            } else if (targetTab === 'reportes') {
                updateReports();
            } else if (targetTab === 'ajustes') {
                loadAdjustments();
            } else if (targetTab === 'compras') {
                loadPurchases();
            } else if (targetTab === 'usuarios') {
                loadUsers();
            } else if (targetTab === 'nomina') {
                loadNominaTab();
            } else if (targetTab === 'configuracion') {
                loadConfiguracionTab();
                if (document.getElementById('subtab-config-usuarios').classList.contains('active')) {
                    loadUsers();
                }
            } else if (targetTab === 'recetas') {
                loadRecetasTab();
            }
        });
    });

    // Subtabs del POS
    const posSubtabs = document.querySelectorAll('.pos-secondary-tabs .filter-btn');
    const posSubtabPanes = document.querySelectorAll('.pos-subtab-pane');
    posSubtabs.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.preventDefault();
            posSubtabs.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            posSubtabPanes.forEach(p => {
                p.classList.remove('active');
                p.style.display = 'none';
            });

            const targetSub = btn.getAttribute('data-pos-subtab');
            const targetPane = document.getElementById(`subtab-pos-${targetSub}`);
            if (targetPane) {
                targetPane.classList.add('active');
                targetPane.style.display = 'block';
            }

            if (targetSub === 'tablet') {
                loadPedidosTabletTab();
            } else if (targetSub === 'kds') {
                loadCocinaKDSTab();
            } else if (targetSub === 'clientes') {
                loadCustomers();
            }
        });
    });

    // Subtabs de Configuración
    const configSubtabs = document.querySelectorAll('.configuracion-tabs .filter-btn');
    const configSubtabPanes = document.querySelectorAll('.config-subtab-pane');
    configSubtabs.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.preventDefault();
            configSubtabs.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            configSubtabPanes.forEach(p => {
                p.classList.remove('active');
                p.style.display = 'none';
            });

            const targetSub = btn.getAttribute('data-config-subtab');
            const targetPane = document.getElementById(`subtab-config-${targetSub}`);
            if (targetPane) {
                targetPane.classList.add('active');
                targetPane.style.display = 'block';
            }

            if (targetSub === 'usuarios') {
                loadUsers();
            }
        });
    });

    // Subtabs del Maestro
    const maestroSubtabs = document.querySelectorAll('.maestro-tabs .filter-btn');
    const maestroSubtabPanes = document.querySelectorAll('.maestro-subtab-pane');
    maestroSubtabs.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.preventDefault();
            maestroSubtabs.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            maestroSubtabPanes.forEach(p => {
                p.classList.remove('active');
                p.style.display = 'none';
            });

            const targetSub = btn.getAttribute('data-maestro-subtab');
            const targetPane = document.getElementById(`subtab-maestro-${targetSub}`);
            if (targetPane) {
                targetPane.classList.add('active');
                targetPane.style.display = 'block';
            }

            if (targetSub === 'items') {
                loadProducts().then(() => renderMaestroTable());
            } else if (targetSub === 'recetas') {
                loadRecetasTab();
            }
        });
    });
}

// CARGA DE DATOS DESDE LA API
async function loadProducts(forceSync = false) {
    try {
        const token = localStorage.getItem('gemaerp_token');
        if (token && token !== 'mock_token_demo') {
            const headers = { 'Authorization': `Bearer ${token}` };
            const response = await fetch(`${API_URL}/productos`, { headers });
            if (response.ok) {
                const data = await response.json();
                await saveProductsToIDB(data);
                products = data;
                setupMobileWizard();
                return;
            }
        }
        throw new Error("Bypassing to offline cache");
    } catch (error) {
        console.log('Loading products from IndexedDB (Offline cache fallback)...');
        const cachedProducts = await getProductsFromIDB();
        if (cachedProducts && cachedProducts.length > 0) {
            products = cachedProducts;
        } else {
            console.error('No cached products available:', error);
        }
    }
    setupMobileWizard();
}
async function loadSuppliers() {
    try {
        const response = await apiFetch('/proveedores');
        if (response.ok) {
            const suppliers = await response.json();
            allSuppliers = suppliers;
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
    await loadCajaMovimientosReport();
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
        { id: 1, sku: 'HAR-001', referencia: 'HARINA-KG', nombre: 'HARINA DE TRIGO POR KG', color: 'GENERAL', talla: 'UNICA', stock_actual: 8, precio_venta: 0, costo_promedio: 4000, porcentaje_iva: 0, tipo_item: 'MATERIA_PRIMA', linea: 'GENERAL', sub_linea: 'GENERAL', unidad_medida: 'KG' },
        { id: 2, sku: 'AZU-001', referencia: 'AZUCAR-KG', nombre: 'AZUCAR REFINADA POR KG', color: 'GENERAL', talla: 'UNICA', stock_actual: 4, precio_venta: 0, costo_promedio: 3000, porcentaje_iva: 0, tipo_item: 'MATERIA_PRIMA', linea: 'GENERAL', sub_linea: 'GENERAL', unidad_medida: 'KG' },
        { id: 3, sku: 'LEC-001', referencia: 'LECHE-LITRO', nombre: 'LECHE ENTERA POR LITRO', color: 'GENERAL', talla: 'UNICA', stock_actual: 4, precio_venta: 0, costo_promedio: 3500, porcentaje_iva: 0, tipo_item: 'MATERIA_PRIMA', linea: 'GENERAL', sub_linea: 'GENERAL', unidad_medida: 'LT' },
        { id: 4, sku: 'PAS-001', referencia: 'PASTEL-ESP', nombre: 'PASTEL ESPECIAL DE BODAS', color: 'GENERAL', talla: 'UNICA', stock_actual: 2, precio_venta: 85000, costo_promedio: 6650, porcentaje_iva: 8, tipo_item: 'PRODUCTO_TERMINADO', linea: 'POSTRES', sub_linea: 'GENERAL', unidad_medida: 'UND' }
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

// INFINITE SCROLL GLOBALS
let currentCatalogPage = 1;
const ITEMS_PER_PAGE = 40;
let currentFilteredList = [];

function handleCatalogScroll(e) {
    const container = e.target;
    // Load more when user is 300px from the bottom
    if (container.scrollTop + container.clientHeight >= container.scrollHeight - 300) {
        const totalPages = Math.ceil(currentFilteredList.length / ITEMS_PER_PAGE);
        if (currentCatalogPage < totalPages) {
            currentCatalogPage++;
            renderCatalog(currentFilteredList, true);
        }
    }
}

function renderCatalog(filteredList = null, append = false) {
    const list = document.getElementById('pos-products-list');
    if (!list) return;

    if (!append) {
        list.innerHTML = '';
        currentCatalogPage = 1;
        const baseList = filteredList || products;
        currentFilteredList = baseList.filter(p => p.activo !== false);
        
        // Setup scroll listener ONCE when container is cleared
        list.removeEventListener('scroll', handleCatalogScroll);
        list.addEventListener('scroll', handleCatalogScroll);
    }

    const listToRender = currentFilteredList;
    const startIndex = (currentCatalogPage - 1) * ITEMS_PER_PAGE;
    const endIndex = startIndex + ITEMS_PER_PAGE;
    const pageItems = listToRender.slice(startIndex, endIndex);

    if (listToRender.length === 0 && !append) {
        list.innerHTML = `
            <div class="empty-cart-message" style="grid-column: 1/-1; padding: 40px; text-align: center;">
                <i class="fa-solid fa-box" style="font-size: 32px; color: var(--text-muted); opacity: 0.5;"></i>
                <p>No se encontraron items</p>
                <span>Intenta con otra búsqueda</span>
            </div>
        `;
        return;
    }

    pageItems.forEach(p => {
        const isLowStock = p.stock_actual <= 3; // Using total_stock from IDB mapping
        const isOutOfStock = p.stock_actual === 0;

        const card = document.createElement('div');
        card.className = `product-card ${isOutOfStock ? 'out-of-stock' : ''}`;
        
        let imgHtml = '';
        if (p.imagen && localStorage.getItem('gemaerp_token') !== 'mock_token_demo') {
            imgHtml = `<div class="product-card-img" style="background-image: url('${API_URL}${p.imagen}'); height: 110px; min-height: 110px; flex-shrink: 0; background-size: cover; background-position: center; border-radius: var(--radius-sm); margin-bottom: 4px; position: relative; border: 1px solid rgba(255,255,255,0.05);">`;
        } else {
            imgHtml = `<div class="product-card-img" style="height: 110px; min-height: 110px; flex-shrink: 0; background-color: rgba(255,255,255,0.05); display: flex; align-items: center; justify-content: center; border-radius: var(--radius-sm); margin-bottom: 4px; position: relative; border: 1px solid rgba(255,255,255,0.1);">
                            <i class="fa-solid fa-apple-whole" style="font-size: 32px; color: var(--text-muted); opacity: 0.5;"></i>`;
        }
        
        card.innerHTML = `
            ${imgHtml}
                <span class="product-ref" style="position: absolute; top: 8px; right: 8px; background: rgba(0,0,0,0.8); color: white; padding: 2px 6px; border-radius: 6px; font-size: 10px; font-weight: 700; letter-spacing: 0.5px; box-shadow: 0 2px 4px rgba(0,0,0,0.5);">${p.referencia}</span>
            </div>
            <div style="display: flex; flex-direction: column; gap: 8px; margin-top: 4px;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span class="product-brand" style="font-size: 9.5px; text-transform: uppercase; color: var(--secondary); font-weight: 800; letter-spacing: 1px;">${p.sub_linea || 'GENERAL'}</span>
                    <span class="product-price" style="font-size: 14px; font-weight: 900; color: #ffffff;">$${Number(p.precio_venta || 0).toLocaleString()}</span>
                </div>
                <div class="product-specs" style="display: flex; gap: 4px; flex-wrap: wrap;">
                    <span class="spec-tag" style="font-size: 8.5px; padding: 2px 6px; background: rgba(255,255,255,0.08); border-radius: 4px; font-weight: 600; color: var(--text-main);">${p.color || 'N/A'}</span>
                    <span class="spec-tag" style="font-size: 8.5px; padding: 2px 6px; background: rgba(255,255,255,0.08); border-radius: 4px; font-weight: 600; color: var(--text-main);">T: ${p.talla || 'N/A'}</span>
                    <span class="spec-tag" style="font-size: 8.5px; padding: 2px 6px; background: rgba(255,255,255,0.08); border-radius: 4px; font-weight: 600; color: var(--text-muted);">${p.linea || 'GENERAL'}</span>
                </div>
            </div>
        `;
        
        card.onclick = () => handlePOSProductClick(p);
        list.appendChild(card);
    });
}

async function loadInventoryMatrix() {
    renderInventoryTable();
}

function renderMatrixInventoryTable() {
    const tbody = document.getElementById('inventory-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';

    matrixProducts.forEach(p => {
        const isLow = p.total_stock <= 3;
        
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><span class="badge" style="background-color: rgba(255,255,255,0.05); color: var(--text-muted); font-size: 10px; font-family: monospace;">${p.sku || 'N/A'}</span></td>
            <td><strong>${p.referencia}</strong></td>
            <td>${p.nombre}</td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${p.linea}</span></td>
            <td><span class="badge ${isLow ? 'badge-inactive' : 'badge-active'}">${p.total_stock} ${(p.unidad_medida || 'UND').toLowerCase()}</span></td>
            <td><strong>$ ${p.precio_venta.toLocaleString()}</strong></td>
            <td class="admin-only-col" style="display:flex; gap: 8px;">
                <button class="action-btn-primary" onclick="openMatrixModal('${p.referencia}')" title="Ver Matriz" style="margin: 0; padding: 4px 8px; font-size: 12px; background: var(--primary);">
                    <i class="fa-solid fa-grid-2"></i> Matriz
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
    applyTableRBAC();
}

function openMatrixModal(referencia) {
    const p = matrixProducts.find(x => x.referencia === referencia);
    if (!p) return;
    
    document.getElementById('matrix-img').src = p.imagen ? `${API_URL}${p.imagen}` : `${API_URL}/uploads/default_shoe.png`;
    document.getElementById('matrix-title').innerText = p.nombre;
    document.getElementById('matrix-ref').innerText = `Ref: ${p.referencia} | Línea: ${p.linea}`;
    document.getElementById('matrix-price').innerText = `$ ${p.precio_venta.toLocaleString()}`;
    
    // Build matrix
    const tallas = [...new Set(p.variantes.map(v => v.talla))].sort();
    const colores = [...new Set(p.variantes.map(v => v.color))].sort();
    
    const thead = document.querySelector('#modal-matrix-overlay thead tr');
    thead.innerHTML = `<th>Color / Talla</th>` + tallas.map(t => `<th>${t}</th>`).join('');
    
    const tbody = document.getElementById('matrix-table-body');
    tbody.innerHTML = '';
    
    colores.forEach(c => {
        let row = `<tr><td><strong>${c}</strong></td>`;
        tallas.forEach(t => {
            const v = p.variantes.find(x => x.color === c && x.talla === t);
            if (v) {
                row += `<td><span class="badge ${v.stock > 0 ? 'badge-active' : 'badge-inactive'}">${v.stock}</span></td>`;
            } else {
                row += `<td>-</td>`;
            }
        });
        row += `</tr>`;
        tbody.innerHTML += row;
    });
    
    document.getElementById('modal-matrix-overlay').classList.add('active');
}

document.getElementById('btn-close-matrix-modal')?.addEventListener('click', () => {
    document.getElementById('modal-matrix-overlay').classList.remove('active');
});


// EVENT LISTENERS PARA FILTROS

document.getElementById('filter-maestro-text')?.addEventListener('input', renderMaestroTable);
document.getElementById('filter-maestro-marca')?.addEventListener('change', renderMaestroTable);
document.getElementById('filter-maestro-linea')?.addEventListener('change', renderMaestroTable);
document.getElementById('filter-maestro-estado')?.addEventListener('change', renderMaestroTable);
document.getElementById('filter-inv-text')?.addEventListener('input', renderInventoryTable);
document.getElementById('filter-inv-marca')?.addEventListener('change', renderInventoryTable);
document.getElementById('filter-inv-linea')?.addEventListener('change', renderInventoryTable);
document.getElementById('filter-inv-stock')?.addEventListener('change', renderInventoryTable);


function renderMaestroTable() {
    const tbody = document.getElementById('maestro-table-body');
    if(!tbody) return;
    tbody.innerHTML = '';

    const textFilter = (document.getElementById('filter-maestro-text')?.value || '').toLowerCase();
    const marcaFilter = (document.getElementById('filter-maestro-marca')?.value || '').toUpperCase();
    const lineaFilter = (document.getElementById('filter-maestro-linea')?.value || '').toUpperCase();
    const estadoFilter = document.getElementById('filter-maestro-estado')?.value || '';

    const groupedProducts = {};
    products.forEach(p => {
        const sku = p.sku || p.referencia || 'SIN-REF';
        if (!groupedProducts[sku]) {
            groupedProducts[sku] = {
                sku: sku,
                referencia: p.referencia,
                nombre: p.nombre,
                linea: p.linea || 'GENERAL',
                marca: p.sub_linea || '',
                precio_venta: p.precio_venta,
                unidad_medida: p.unidad_medida || 'UND',
                stock_total: 0,
                activos: 0,
                total_variantes: 0,
                activo: false,
                variantes: []
            };
        }
        groupedProducts[sku].stock_total += p.stock_actual;
        groupedProducts[sku].total_variantes++;
        if(p.activo) groupedProducts[sku].activos++;
        groupedProducts[sku].activo = (groupedProducts[sku].activos > 0);
        groupedProducts[sku].variantes.push(p);
    });

    const groupedArray = Object.values(groupedProducts);

    const filteredArray = groupedArray.filter(g => {
        if (marcaFilter && g.marca.toUpperCase() !== marcaFilter) return false;
        if (textFilter && !g.referencia.toLowerCase().includes(textFilter) && !g.nombre.toLowerCase().includes(textFilter) && !g.sku.toLowerCase().includes(textFilter)) return false;
        if (lineaFilter && g.linea.toUpperCase() !== lineaFilter) return false;
        if (estadoFilter === 'activos' && !g.activo) return false;
        if (estadoFilter === 'inactivos' && g.activo) return false;
        return true;
    });

    filteredArray.forEach(g => {
        const tr = document.createElement('tr');
        
        const estadoBadge = g.activo
            ? `<span class="badge" style="background-color: rgba(34, 197, 94, 0.15); color: #22c55e; border: 1px solid rgba(34, 197, 94, 0.3); font-weight: 600;"><i class="fa-solid fa-circle-check"></i> Activo</span>`
            : `<span class="badge" style="background-color: rgba(239, 68, 68, 0.15); color: #ef4444; border: 1px solid rgba(239, 68, 68, 0.3); font-weight: 600;"><i class="fa-solid fa-circle-xmark"></i> Inactivo</span>`;

        const toggleBtn = g.activo
            ? `<button class="action-btn-danger" onclick="toggleProductoEstado('${g.referencia}', false)" title="Inactivar / Apagar del catálogo" style="padding: 6px 10px; font-size: 12px; background: rgba(239, 68, 68, 0.15); color: #ef4444; border: 1px solid rgba(239, 68, 68, 0.3); display: inline-flex; align-items: center; gap: 4px;">
                <i class="fa-solid fa-power-off"></i> Apagar
               </button>`
            : `<button class="action-btn-primary" onclick="toggleProductoEstado('${g.referencia}', true)" title="Activar / Encender en catálogo" style="padding: 6px 10px; font-size: 12px; background: rgba(34, 197, 94, 0.15); color: #22c55e; border: 1px solid rgba(34, 197, 94, 0.3); display: inline-flex; align-items: center; gap: 4px;">
                <i class="fa-solid fa-power-off"></i> Encender
               </button>`;

        tr.innerHTML = `
            <td><strong>${g.sku}</strong></td>
            <td>${g.referencia}</td>
            <td>${g.nombre}</td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${g.linea}</span></td>
            <td><span class="badge badge-active">${g.stock_total} ${(g.unidad_medida || 'UND').toLowerCase()}</span></td>
            <td><strong>$ ${g.precio_venta.toLocaleString()}</strong></td>
            <td style="text-align: center;">${estadoBadge}</td>
            <td class="admin-only-col" style="display:flex; justify-content: center; gap: 6px; align-items: center;">
                <button class="action-btn-primary" onclick="verMatriz('${g.referencia}')" title="Ver Cuadrícula" style="padding: 6px 8px; font-size: 12px; background: var(--primary);">
                    <i class="fa-solid fa-table-cells"></i> Matriz
                </button>
                <button class="action-btn-primary" onclick="openEditShoeModal('${g.referencia}')" title="Editar Información Base" style="padding: 6px 8px; font-size: 12px; background: #e67e22;">
                    <i class="fa-solid fa-pen"></i> Editar
                </button>
                ${toggleBtn}
            </td>
        `;
        tbody.appendChild(tr);
    });
    
    if (filteredArray.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding: 20px; color: var(--text-muted);">No hay referencias que coincidan con los filtros.</td></tr>`;
    }
    applyTableRBAC();
}

window.toggleProductoEstado = async function(referencia, nuevoEstado) {
    const accion = nuevoEstado ? "activar / encender en el catálogo" : "inactivar / apagar del catálogo y POS";
    if (!confirm(`¿Está seguro de que desea ${accion} la referencia "${referencia}"?`)) {
        return;
    }
    try {
        const response = await apiFetch(`/productos/referencia/${encodeURIComponent(referencia)}/estado`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ activo: nuevoEstado })
        });
        if (response.ok) {
            const resData = await response.json();
            showToast(resData.message || `Referencia ${nuevoEstado ? 'activada' : 'inactivada'} con éxito.`, 'success');
            await loadProducts(true);
            renderMaestroTable();
            if (typeof renderCatalog === 'function') {
                renderCatalog();
            }
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail || 'No se pudo cambiar el estado.'}`);
        }
    } catch (e) {
        console.error('Error al cambiar estado del producto', e);
        alert('Error de conexión con el servidor.');
    }
};

function renderInventoryTable() {
    const tbody = document.getElementById('inventory-table-body');
    if(!tbody) return;
    tbody.innerHTML = '';

    // Obtener valores de los filtros
    const textFilter = (document.getElementById('filter-inv-text')?.value || '').toLowerCase();
    const marcaFilter = (document.getElementById('filter-inv-marca')?.value || '').toUpperCase();
    const lineaFilter = (document.getElementById('filter-inv-linea')?.value || '').toUpperCase();
    const stockFilter = document.getElementById('filter-inv-stock')?.value || '';

    // Filtrar productos individualmente
    const filteredArray = products.filter(p => {
        if (marcaFilter && (p.sub_linea||p.marca||'').toUpperCase() !== marcaFilter) return false;
        if (textFilter && !(p.referencia||'').toLowerCase().includes(textFilter) && !(p.nombre||'').toLowerCase().includes(textFilter)) return false;
        if (lineaFilter && (p.linea||'').toUpperCase() !== lineaFilter) return false;
        
        const st = p.stock_actual || 0;
        if (stockFilter === 'con_stock' && st <= 0) return false;
        if (stockFilter === 'bajo_stock' && (st <= 0 || st > 3)) return false;
        if (stockFilter === 'sin_stock' && st > 0) return false;

        return true;
    });

    // Renderizar
    filteredArray.forEach(g => {
        const isLow = g.stock_actual <= 3 && g.stock_actual > 0;
        const isOut = g.stock_actual === 0;

        let stockBadgeClass = 'badge-active';
        if (isLow) stockBadgeClass = 'badge-warning';
        if (isOut) stockBadgeClass = 'badge-inactive';

        const tr = document.createElement('tr');
        const nombreExt = `<div style="display:flex; flex-direction:column; gap:4px;">
            <span>${g.nombre}</span>
            <small style="color:var(--text-muted); font-size:11px;">Color: <strong style="color:var(--text-main)">${g.color || 'N/A'}</strong> | Talla: <strong style="color:var(--text-main)">${g.talla || 'N/A'}</strong></small>
        </div>`;

        tr.innerHTML = `
            <td><span class="badge" style="background-color: rgba(255,255,255,0.05); color: var(--text-muted); font-size: 10px; font-family: monospace;">${g.sku || 'N/A'}</span></td>
            <td><strong>${g.referencia}</strong></td>
            <td>${nombreExt}</td>
            <td><span class="badge" style="background-color: var(--bg-surface-hover); color: var(--text-main)">${g.linea}</span></td>
            <td><span class="badge ${stockBadgeClass}">${g.stock_actual} ${(g.unidad_medida || 'UND').toLowerCase()}</span></td>
            <td><strong>$ ${g.precio_venta.toLocaleString()}</strong></td>
            <td class="admin-only-col" style="text-align: center; vertical-align: middle;">-</td>
        `;
        tbody.appendChild(tr);
    });

    // Si no hay resultados
    if (filteredArray.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 20px; color: var(--text-muted);">No hay referencias que coincidan con los filtros.</td></tr>`;
    }

    applyTableRBAC();
}


// LOGICA DEL MODAL DE MATRIZ
function verMatriz(referencia) {
    // Buscar todas las variantes que coinciden con esta referencia
    const variantes = products.filter(p => (p.sku || p.referencia) === referencia);
    if(variantes.length === 0) return alert("No se encontraron variantes para " + referencia);
    
    // Encontrar colores únicos y tallas únicas
    const coloresMap = new Set();
    const tallasMap = new Set();
    variantes.forEach(v => {
        coloresMap.add(v.color || 'Unico');
        tallasMap.add(v.talla || 'Unica');
    });
    
    const colores = Array.from(coloresMap).sort();
    const tallas = Array.from(tallasMap).sort((a,b) => parseFloat(a) - parseFloat(b)); // Sort numéricamente si son números
    
    // Crear tabla matricial
    let html = `<table class="app-table" style="margin-top: 16px;">
                    <thead>
                        <tr>
                            <th>Color \ Talla</th>`;
    tallas.forEach(t => { html += `<th>${t}</th>`; });
    html += `           </tr>
                    </thead>
                    <tbody>`;
                    
    colores.forEach(c => {
        html += `<tr><td><strong>${c}</strong></td>`;
        tallas.forEach(t => {
            const v = variantes.find(x => (x.color || 'Unico') === c && (x.talla || 'Unica') === t);
            if(v) {
                const isLow = v.stock_actual <= 3 && v.stock_actual > 0;
                const badge = isLow ? 'badge-warning' : (v.stock_actual === 0 ? 'badge-inactive' : 'badge-active');
                html += `<td>
                            <div style="display:flex; flex-direction:column; align-items:center; gap: 4px;">
                                <span class="badge ${badge}">${v.stock_actual}</span>
                                <div style="display:flex; gap: 4px;">
                                    <button class="action-btn-primary" onclick="loadKardex(${v.id}, '${v.nombre.replace(/'/g, "\'")}', '${v.sku}', ${v.stock_actual})" title="Kardex" style="padding: 2px 6px; font-size: 10px;"><i class="fa-solid fa-list"></i></button>
                                </div>
                            </div>
                         </td>`;
            } else {
                html += `<td style="color: var(--border-color); text-align:center;">-</td>`;
            }
        });
        html += `</tr>`;
    });
    
    html += `</tbody></table>`;
    
    document.getElementById('matriz-content').innerHTML = html;
    document.getElementById('matriz-title').innerText = `Matriz de Inventario: ${referencia}`;
    document.getElementById('modal-matriz-overlay').classList.add('active');
}

function renderSuppliersTable(suppliers) {
    const tbody = document.getElementById('suppliers-table-body');
    tbody.innerHTML = '';
    
    suppliers.forEach(p => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><strong>${p.nit}</strong></td>
            <td><strong>${p.razon_social}</strong></td>
            <td>${p.telefono || '-'}</td>
            <td>${p.email || '-'}</td>
            <td>${p.ciudad || '-'}</td>
            <td>${p.lead_time_dias} días</td>
            <td><span class="badge ${p.activo ? 'badge-active' : 'badge-inactive'}">${p.activo ? 'ACTIVO' : 'INACTIVO'}</span></td>
            <td class="admin-only-col">
                <div style="display:flex; gap: 8px;">
                    <button class="action-btn-primary" onclick="editarProveedor(${p.id})" title="Editar" style="margin: 0; padding: 4px 8px; font-size: 12px;">
                        <i class="fa-solid fa-pen"></i>
                    </button>
                    <button class="action-btn-danger" onclick="desactivarProveedor(${p.id}, ${p.activo})" title="Cambiar Estado" style="margin: 0; padding: 4px 8px; font-size: 12px;">
                        <i class="fa-solid fa-power-off"></i>
                    </button>
                </div>
            </td>
        `;
        tbody.appendChild(tr);
    });
    applyTableRBAC();
}

function renderCustomersTable(customers) {
    const tbody = document.getElementById('customers-table-body');
    if (!tbody) return;
    tbody.innerHTML = '';
    
    customers.forEach(c => {
        const tr = document.createElement('tr');
        const deleteButton = c.id === 1 ? '' : `
            <button class="action-btn-danger" onclick="desactivarCliente(${c.id}, ${c.activo})" title="Cambiar Estado" style="margin: 0; padding: 4px 8px; font-size: 12px;">
                <i class="fa-solid fa-power-off"></i>
            </button>
        `;
        const editButton = c.id === 1 ? '' : `
            <button class="action-btn-primary" onclick="editarCliente(${c.id}, '${c.nit}', '${c.nombre}', '${c.telefono}', '${c.email}', '${c.ciudad}', '${c.direccion}', ${c.aceptacion_tratamiento_datos || 0})" title="Editar" style="margin: 0; padding: 4px 8px; font-size: 12px;">
                <i class="fa-solid fa-pen"></i>
            </button>
        `;
        tr.innerHTML = `
            <td><strong>${c.nit}</strong></td>
            <td>${c.nombre}</td>
            <td>${c.telefono || '-'}</td>
            <td>${c.email || '-'}</td>
            <td>${c.ciudad || '-'}</td>
            <td><span class="badge ${c.activo ? 'badge-active' : 'badge-inactive'}">${c.activo ? 'ACTIVO' : 'INACTIVO'}</span></td>
            <td class="admin-only-col">
                <div style="display:flex; gap: 8px;">
                    ${editButton}
                    ${deleteButton}
                </div>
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

// MODIFICADORES DE PRODUCTO POS
let activeModifiersProduct = null;
let activeModifiersList = [];

async function handlePOSProductClick(product) {
    try {
        const response = await apiFetch(`/productos/${product.id}/modificadores`);
        if (response.ok) {
            const modifiers = await response.json();
            if (modifiers && modifiers.length > 0) {
                openModifiersModal(product, modifiers);
                return;
            }
        }
    } catch (e) {
        console.error("Error al obtener modificadores", e);
    }
    addToCart(product);
}

function openModifiersModal(product, modifiers) {
    activeModifiersProduct = product;
    activeModifiersList = modifiers;
    
    document.getElementById('pos-modifiers-title').innerText = `Personalizar ${product.nombre}`;
    document.getElementById('pos-modifiers-base-price').innerText = `$ ${product.precio_venta.toLocaleString(undefined, {minimumFractionDigits: 2})}`;
    document.getElementById('pos-modifiers-total-price').innerText = `$ ${product.precio_venta.toLocaleString(undefined, {minimumFractionDigits: 2})}`;
    
    const container = document.getElementById('pos-modifiers-list');
    container.innerHTML = '';
    
    modifiers.forEach(mod => {
        const div = document.createElement('div');
        div.style.display = 'flex';
        div.style.alignItems = 'center';
        div.style.justifyContent = 'space-between';
        div.style.padding = '8px 12px';
        div.style.background = 'var(--bg-sidebar)';
        div.style.borderRadius = '6px';
        div.style.border = '1px solid var(--border-color)';
        
        const left = document.createElement('div');
        left.style.display = 'flex';
        left.style.alignItems = 'center';
        left.style.gap = '8px';
        
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.className = 'pos-modifier-checkbox';
        checkbox.value = mod.id;
        checkbox.dataset.price = mod.precio_adicional;
        checkbox.dataset.name = mod.nombre;
        checkbox.dataset.type = mod.tipo;
        checkbox.style.width = '18px';
        checkbox.style.height = '18px';
        checkbox.style.cursor = 'pointer';
        checkbox.onchange = updateModifiersTotalPrice;
        
        const label = document.createElement('label');
        label.innerText = mod.nombre;
        label.style.cursor = 'pointer';
        label.style.fontWeight = '500';
        label.style.fontSize = '13px';
        label.onclick = () => checkbox.click();
        
        left.appendChild(checkbox);
        left.appendChild(label);
        
        const right = document.createElement('span');
        if (mod.tipo === 'ADICION') {
            right.innerText = mod.precio_adicional > 0 ? `+ $ ${mod.precio_adicional.toLocaleString()}` : 'Gratis';
            right.style.color = 'var(--primary)';
        } else {
            right.innerText = 'Quitar';
            right.style.color = 'var(--text-muted)';
        }
        right.style.fontSize = '12px';
        right.style.fontWeight = '600';
        
        div.appendChild(left);
        div.appendChild(right);
        container.appendChild(div);
    });
    
    document.getElementById('modal-pos-modifiers').classList.add('active');
    document.getElementById('modal-pos-modifiers').style.display = 'flex';
}

function updateModifiersTotalPrice() {
    if (!activeModifiersProduct) return;
    let total = parseFloat(activeModifiersProduct.precio_venta);
    document.querySelectorAll('.pos-modifier-checkbox:checked').forEach(cb => {
        const price = parseFloat(cb.dataset.price) || 0;
        if (cb.dataset.type === 'ADICION') {
            total += price;
        }
    });
    document.getElementById('pos-modifiers-total-price').innerText = `$ ${total.toLocaleString(undefined, {minimumFractionDigits: 2})}`;
}

// Bind modal controls on load
document.getElementById('btn-close-pos-modifiers')?.addEventListener('click', () => {
    document.getElementById('modal-pos-modifiers').classList.remove('active');
    document.getElementById('modal-pos-modifiers').style.display = 'none';
    activeModifiersProduct = null;
    activeModifiersList = [];
});

document.getElementById('btn-confirm-pos-modifiers')?.addEventListener('click', () => {
    if (!activeModifiersProduct) return;
    
    let extraPrice = 0;
    let selectedNotes = [];
    
    document.querySelectorAll('.pos-modifier-checkbox:checked').forEach(cb => {
        const price = parseFloat(cb.dataset.price) || 0;
        if (cb.dataset.type === 'ADICION') {
            extraPrice += price;
            selectedNotes.push(`+ ${cb.dataset.name}`);
        } else {
            selectedNotes.push(`SIN ${cb.dataset.name}`);
        }
    });
    
    const finalPrice = parseFloat(activeModifiersProduct.precio_venta) + extraPrice;
    const notesStr = selectedNotes.join(', ');
    
    // Add to cart custom item
    const existIdx = cart.findIndex(it => it.id === activeModifiersProduct.id && it.notas === notesStr);
    if (existIdx > -1) {
        cart[existIdx].qty += 1;
    } else {
        cart.push({
            id: activeModifiersProduct.id,
            sku: activeModifiersProduct.sku,
            nombre: activeModifiersProduct.nombre,
            color: activeModifiersProduct.color,
            talla: activeModifiersProduct.talla,
            precio: finalPrice,
            iva_porc: activeModifiersProduct.porcentaje_iva,
            qty: 1,
            notas: notesStr
        });
    }
    
    renderCart();
    
    // Close modal
    document.getElementById('modal-pos-modifiers').classList.remove('active');
    document.getElementById('modal-pos-modifiers').style.display = 'none';
    activeModifiersProduct = null;
    activeModifiersList = [];
});

// CARRITO Y VENTA POS
function addToCart(product) {
    const userStr = localStorage.getItem('gemaerp_user');
    if (userStr) {
        const user = JSON.parse(userStr);
        if (user.rol === 'AUDITOR') {
            alert('El rol AUDITOR no tiene permisos para agregar productos al carrito o realizar ventas.');
            return;
        }
    }
    const existIdx = cart.findIndex(it => it.id === product.id);
    
    if (existIdx > -1) {
        /* Límite de stock removido */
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
                <span>Selecciona items del catálogo o escanea un código de barras</span>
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
                <span class="cart-item-details">Ref/Talla: ${it.color || 'N/A'} / T: ${it.talla || 'N/A'}${it.notas ? `<br><span style="color: var(--primary); font-size: 11px; font-weight: 600;">Modif: ${it.notas}</span>` : ''}</span>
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
    
    /* Límite de stock removido */
    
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
        const username = document.getElementById('login-username').value.trim().toUpperCase();
        const password = document.getElementById('login-password').value.trim();
        
        // MODO DEMO PARA NETLIFY (Frontend estático)
        if (username === 'DEMO' && password === 'demo') {
            const mockUser = { id: 1, username: 'demo', nombre: 'Modo Demo', rol: 'ADMIN' };
            localStorage.setItem('gemaerp_token', 'mock_token_demo');
            localStorage.setItem('gemaerp_user', JSON.stringify(mockUser));
            document.getElementById('login-screen').classList.remove('active');
            document.getElementById('form-login').reset();
            applyRBAC(mockUser.rol);
            await initApp();
            alert('¡Bienvenido al Modo DEMO! Al estar en Netlify, estás operando con datos locales y algunas funciones de guardado no estarán disponibles.');
            return;
        }

        try {
            const response = await fetch(`${API_URL}/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, password })
            });
            
            if (response.ok) {
                const data = await response.json();
                localStorage.setItem('gemaerp_token', data.access_token);
                localStorage.setItem('gemaerp_user', JSON.stringify(data.user));
                
                document.getElementById('profile-user-name').innerText = data.user.nombre;
                document.getElementById('profile-user-role').innerText = data.user.rol === 'ADMIN' ? 'Administrador' : 'Operador';
                
                if (data.debe_cambiar_clave) {
                    document.getElementById('login-screen').classList.remove('active');
                    document.getElementById('modal-cambio-clave-obligatorio').classList.add('active');
                    return;
                }
                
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
            const token = localStorage.getItem('gemaerp_token');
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
        
        const colorVal = document.getElementById('shoe-color').value.trim() || 'GENERAL';
        const sizeVal = document.getElementById('shoe-size').value.trim() || 'UNICA';
        const idUnidad = parseInt(document.getElementById('shoe-unit').value) || 1;
        const tipoItem = document.getElementById('shoe-type').value || 'PRODUCTO';

        const btnSubmit = e.target.querySelector('button[type="submit"]');
        const originalText = btnSubmit.innerText;
        btnSubmit.innerText = 'Guardando item...';
        btnSubmit.disabled = true;

        try {
            let baseSku = '[AUTO-GENERADO]';
            if (skuInput && skuInput.value === '[AUTO-GENERADO]') {
                try {
                    const skuRes = await apiFetch('/productos/next-sku');
                    if (skuRes.ok) {
                        const skuData = await skuRes.json();
                        baseSku = skuData.sku;
                    }
                } catch(e) { console.error('Error fetching next-sku', e); }
            } else if (skuInput && skuInput.value) {
                baseSku = skuInput.value.trim();
            }

            const newProduct = {
                sku: baseSku,
                referencia: document.getElementById('shoe-ref').value.trim(),
                nombre: document.getElementById('shoe-name').value.toUpperCase().trim(),
                linea: document.getElementById('shoe-gender').value,
                sub_linea: document.getElementById('shoe-brand').value,
                precio_venta: parseFloat(document.getElementById('shoe-price').value),
                costo_promedio: parseFloat(document.getElementById('shoe-cost').value) || 0.0,
                porcentaje_iva: parseFloat(document.getElementById('shoe-iva').value),
                punto_reorden: parseInt(document.getElementById('shoe-reorder').value) || 5,
                imagen: photoUrlInput.value,
                color: colorVal.toUpperCase(),
                talla: sizeVal.toUpperCase(),
                tipo_item: tipoItem,
                id_unidad: idUnidad
            };

            const response = await apiFetch('/productos', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(newProduct)
            });

            if (response.ok) {
                alert('¡Item registrado con éxito!');
                closeShoeModal();
                loadProducts(true);
                loadInventoryMatrix();
            } else {
                const data = await response.json();
                alert(`Error: ${data.detail}`);
            }
        } catch (err) {
            alert('Error de conexión al crear item.');
        } finally {
            btnSubmit.innerText = originalText;
            btnSubmit.disabled = false;
        }
    });

    // MODAL EDITAR ZAPATO MAESTRO
    const modalEditShoe = document.getElementById('modal-edit-shoe-overlay');
    const editPhotoFileInput = document.getElementById('edit-shoe-photo-file');
    const editPhotoUrlInput = document.getElementById('edit-shoe-photo-url');
    const editPhotoPreview = document.getElementById('edit-shoe-photo-preview');
    const editPhotoPreviewIcon = document.getElementById('edit-shoe-photo-preview-icon');

    window.openEditShoeModal = (referencia) => {
        const variantes = products.filter(x => x.referencia === referencia);
        if (!variantes || variantes.length === 0) return;

        const p = variantes[0];

        document.getElementById('edit-shoe-ref').value = p.referencia;
        document.getElementById('edit-shoe-name').value = p.nombre;
        document.getElementById('edit-shoe-gender').value = p.linea;
        document.getElementById('edit-shoe-brand').value = p.sub_linea || '';
        document.getElementById('edit-shoe-price').value = p.precio_venta;
        document.getElementById('edit-shoe-type').value = p.tipo_item || 'PRODUCTO';
        document.getElementById('edit-shoe-active').value = (p.activo !== false) ? '1' : '0';
        
        if (variantes.length === 1) {
            document.getElementById('edit-shoe-color').value = p.color || '';
            document.getElementById('edit-shoe-size').value = p.talla || '';
        } else {
            document.getElementById('edit-shoe-color').value = '';
            document.getElementById('edit-shoe-size').value = '';
        }
        document.getElementById('edit-shoe-cost').value = '';
        document.getElementById('edit-shoe-iva').value = '';
        document.getElementById('edit-shoe-reorder').value = '';
        document.getElementById('edit-shoe-unit').value = p.id_unidad || '';
        
        if (p.imagen && p.imagen !== '/uploads/default_shoe.png') {
            editPhotoUrlInput.value = p.imagen;
            editPhotoPreview.style.backgroundImage = `url('${API_URL}${p.imagen}')`;
            if (editPhotoPreviewIcon) editPhotoPreviewIcon.style.display = 'none';
        } else {
            editPhotoUrlInput.value = '';
            editPhotoPreview.style.backgroundImage = "url('/uploads/default_shoe.png')";
            if (editPhotoPreviewIcon) editPhotoPreviewIcon.style.display = 'block';
        }

        modalEditShoe.classList.add('active');
    };

    const closeEditShoeModal = () => {
        modalEditShoe.classList.remove('active');
        document.getElementById('form-edit-shoe').reset();
    };

    document.getElementById('btn-close-edit-shoe-modal')?.addEventListener('click', closeEditShoeModal);
    document.getElementById('btn-cancel-edit-shoe')?.addEventListener('click', closeEditShoeModal);

    editPhotoFileInput?.addEventListener('change', async (e) => {
        const file = e.target.files[0];
        if (!file) return;

        const formData = new FormData();
        formData.append('file', file);

        try {
            const token = localStorage.getItem('gemaerp_token');
            const response = await fetch(`${API_URL}/productos/upload-image`, {
                method: 'POST',
                headers: token ? { 'Authorization': `Bearer ${token}` } : {},
                body: formData
            });

            if (response.ok) {
                const data = await response.json();
                editPhotoUrlInput.value = data.url;
                editPhotoPreview.style.backgroundImage = `url('${API_URL}${data.url}')`;
                if (editPhotoPreviewIcon) editPhotoPreviewIcon.style.display = 'none';
            } else {
                const err = await response.json();
                alert(`Error al subir imagen: ${err.detail || 'Ocurrió un error.'}`);
            }
        } catch (err) {
            console.error(err);
            alert('Error de red al intentar subir la imagen.');
        }
    });

    document.getElementById('form-edit-shoe')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const referencia = document.getElementById('edit-shoe-ref').value;
        const updateData = {
            nombre: document.getElementById('edit-shoe-name').value.toUpperCase(),
            linea: document.getElementById('edit-shoe-gender').value,
            sub_linea: document.getElementById('edit-shoe-brand').value,
            precio_venta: parseFloat(document.getElementById('edit-shoe-price').value),
            imagen: editPhotoUrlInput.value || null,
            tipo_item: document.getElementById('edit-shoe-type').value
        };
        
        const colorVal = document.getElementById('edit-shoe-color').value;
        const sizeVal = document.getElementById('edit-shoe-size').value;
        const costVal = document.getElementById('edit-shoe-cost').value;
        const ivaVal = document.getElementById('edit-shoe-iva').value;
        const reorderVal = document.getElementById('edit-shoe-reorder').value;
        const unitVal = document.getElementById('edit-shoe-unit').value;
        
        if (colorVal) updateData.color = colorVal.toUpperCase();
        if (sizeVal) updateData.talla = sizeVal;
        if (costVal) updateData.costo_promedio = parseFloat(costVal);
        if (ivaVal) updateData.porcentaje_iva = parseFloat(ivaVal);
        if (reorderVal) updateData.punto_reorden = parseInt(reorderVal);
        if (unitVal) updateData.id_unidad = parseInt(unitVal);
        const activeVal = document.getElementById('edit-shoe-active')?.value;
        if (activeVal !== undefined && activeVal !== '') {
            updateData.activo = (activeVal === '1');
        }

        try {
            const response = await apiFetch(`/productos/referencia/${referencia}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(updateData)
            });

            if (response.ok) {
                showToast('¡Referencia actualizada con éxito!', 'success');
                closeEditShoeModal();
                await loadProducts(true);
                renderMaestroTable();
                loadInventoryMatrix();
                if (typeof renderCatalog === 'function') {
                    renderCatalog();
                }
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
            } else if (filterVal) {
                const filtered = products.filter(p => (p.linea || '').toUpperCase() === filterVal.toUpperCase());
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
    const id = document.getElementById('customer-id').value;
    const consent = document.getElementById('customer-habeas-data').checked;
    const body = {
        nit: document.getElementById('customer-nit').value,
        nombre: document.getElementById('customer-name').value,
        telefono: document.getElementById('customer-phone').value,
        email: document.getElementById('customer-email').value,
        direccion: document.getElementById('customer-address').value,
        ciudad: document.getElementById('customer-city').value
    };
    try {
        let url = '/clientes';
        let method = 'POST';
        if (id) {
            url = `/clientes/${id}`;
            method = 'PUT';
        }
        const response = await apiFetch(url, {
            method: method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        if (response.ok) {
            // Guardar Habeas Data
            const customersRes = await apiFetch('/clientes');
            if (customersRes.ok) {
                const list = await customersRes.json();
                const matched = list.find(c => c.nit.toUpperCase() === body.nit.toUpperCase());
                if (matched) {
                    await apiFetch(`/clientes/${matched.id}/tratamiento_datos`, {
                        method: 'PATCH',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ aceptacion_tratamiento_datos: consent })
                    });
                }
            }
            alert(id ? 'Cliente actualizado.' : 'Cliente registrado.');
            closeCustomerModal();
            loadCustomers();
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        console.error(err);
        alert('Error al guardar cliente: ' + err.message);
    }
});

    // MODAL REGISTRO PROVEEDOR
    const modalAddSupplier = document.getElementById('modal-add-supplier-overlay');
    document.getElementById('btn-add-supplier').addEventListener('click', () => {
        document.getElementById('modal-supplier-title').textContent = 'Registrar Nuevo Proveedor';
        document.getElementById('supplier-id').value = '';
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
        const id = document.getElementById('supplier-id').value;
        const body = {
            nit: document.getElementById('supplier-nit').value,
            razon_social: document.getElementById('supplier-name').value.toUpperCase(),
            telefono: document.getElementById('supplier-phone').value,
            email: document.getElementById('supplier-email').value,
            direccion: document.getElementById('supplier-address').value,
            ciudad: document.getElementById('supplier-city').value,
            lead_time_dias: parseInt(document.getElementById('supplier-leadtime').value) || 3,
            tipo_persona: document.getElementById('supplier-type').value,
            digito_verificacion: document.getElementById('supplier-dv').value,
            regimen_fiscal: document.getElementById('supplier-regimen').value,
            condicion_pago: document.getElementById('supplier-payment-term').value,
            banco_nombre: document.getElementById('supplier-bank-name').value,
            banco_tipo_cuenta: document.getElementById('supplier-bank-account-type').value,
            banco_numero_cuenta: document.getElementById('supplier-bank-account-number').value
        };
        try {
            let url = '/proveedores';
            let method = 'POST';
            if (id) {
                url = `/proveedores/${id}`;
                method = 'PUT';
            }
            const response = await apiFetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });

            if (response.ok) {
                alert('Proveedor guardado con éxito.');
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
            talla: it.talla,
            notas: it.notas || null
        }));

        const userObj = JSON.parse(localStorage.getItem('gemaerp_user') || '{}');

        const salePayload = {
            id_cliente: parseInt(document.getElementById('cart-customer').value) || 1,
            id_usuario_vende: userObj.id || 1,
            medio_pago: selectedPaymentMethod,
            abono_inicial: abono_inicial,
            items: itemsToSend,
            observaciones: `VENTA POS WEB - ${selectedPaymentMethod}`,
            id_pedido_mesa: loadedTableOrderId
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
                loadedTableOrderId = null;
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
        
        let nameAndSize = `${it.nombre.substring(0, 24)}`;
        if (it.talla && it.talla !== 'N/A' && it.talla !== '') nameAndSize += ` (T:${it.talla})`;
        let modifiersLine = "";
        if (it.notas) {
            modifiersLine = `    Modif: ${it.notas}\n`;
        }
        const qtyAndPrice = `  ${it.qty} x $${(it.precio).toLocaleString()} = $${(itemTotal).toLocaleString()}`;
        const line = `${nameAndSize}\n${modifiersLine}${qtyAndPrice}\n`;
        itemsLines += line;
    });

    const receivedVal = selectedPaymentMethod === 'EFECTIVO' ? (parseFloat(document.getElementById('checkout-received').value) || totalVal) : totalVal;
    const changeVal = selectedPaymentMethod === 'EFECTIVO' ? (receivedVal - totalVal) : 0;
    
    const customerSelect = document.getElementById('cart-customer');
    const customerText = customerSelect.options[customerSelect.selectedIndex]?.text || 'CONSUMIDOR FINAL';
    let cName = customerText;
    let cNit = "";
    if (customerText.includes(' - NIT ')) {
        const parts = customerText.split(' - NIT ');
        cName = parts[0];
        cNit = `\nNIT: ${parts[1]}`;
    }
    const userObj = JSON.parse(localStorage.getItem('gemaerp_user') || '{}');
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
Cliente: ${cName}${cNit}
--------------------------------
DETALLE DE ARTÍCULOS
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
                loadProducts(true);
                loadInventoryMatrix();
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
            <td>
                <button class="action-btn-primary" onclick="viewAdjustment(${adj.id})" title="Ver Detalle" style="padding: 2px 6px; font-size: 11px;">
                    <i class="fa-solid fa-eye"></i>
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// Logic for Viewing Adjustment Details
window.viewAdjustment = async (id) => {
    try {
        const response = await apiFetch(`/inventario/ajustes/${id}`);
        if (response.ok) {
            const data = await response.json();
            
            // Re-fetch adjustments list to get metadata (bodega, motivo, etc.) since detail endpoint only returns items.
            // A more optimized way would be to get metadata from `data`, but wait! `obtener_detalle_ajuste` only returns the items array!
            // I need to fetch the adjustments list and find the adjustment metadata from there.
            const listResponse = await apiFetch('/inventario/ajustes');
            const listData = await listResponse.json();
            const adjHeader = listData.find(a => a.id === id);
            
            if (!adjHeader) {
                alert('No se encontró la cabecera del ajuste.');
                return;
            }
            
            document.getElementById('view-adj-id').innerText = `ADJ-${id}`;
            document.getElementById('view-adj-motivo').innerText = adjHeader.motivo;
            document.getElementById('view-adj-tipo').innerText = adjHeader.tipo_movimiento;
            document.getElementById('view-adj-date').innerText = new Date(adjHeader.fecha).toLocaleString();
            document.getElementById('view-adj-user').innerText = adjHeader.usuario_nombre || 'ADMIN';
            document.getElementById('view-adj-bodega').innerText = adjHeader.bodega_nombre || 'Bodega Principal';
            document.getElementById('view-adj-total').innerText = (adjHeader.total || 0).toLocaleString();
            document.getElementById('view-adj-obs').innerText = adjHeader.observaciones || 'Sin observaciones.';
            
            const itemsBody = document.getElementById('view-adj-items-table');
            itemsBody.innerHTML = '';
            
            data.forEach(it => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${it.nombre}</strong></td>
                    <td>${it.sku}</td>
                    <td style="text-align: right;">${it.cantidad}</td>
                    <td style="text-align: right;">$ ${it.costo_unitario.toLocaleString()}</td>
                    <td style="text-align: right;"><strong>$ ${it.total_linea.toLocaleString()}</strong></td>
                `;
                itemsBody.appendChild(tr);
            });
            
            document.getElementById('modal-view-adj-overlay').classList.add('active');
        } else {
            alert('Error al obtener los detalles del Ajuste');
        }
    } catch (e) {
        console.error('Error visualizando Ajuste:', e);
        alert('Error de conexión al obtener detalles');
    }
};

document.getElementById('btn-close-view-adj-modal').addEventListener('click', () => {
    document.getElementById('modal-view-adj-overlay').classList.remove('active');
});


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
            loadProducts(true);
                loadInventoryMatrix();
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        alert('Error de conexión.');
    }
});


// --- COMPRAS (ÓRDENES DE COMPRA & ENTRADAS DE ALMACÉN) ---
let allPurchaseOrders = [];
let allStockEntries = [];

async function loadPurchases() {
    await loadPurchaseOrders();
    await loadStockEntries();
    populateFilterSuppliers();
}

async function loadPurchaseOrders() {
    try {
        const response = await apiFetch('/compras/ordenes');
        if (response.ok) {
            allPurchaseOrders = await response.json();
            applyComprasFilter();
        }
    } catch (e) {
        console.error('Error al cargar órdenes de compra:', e);
    }
}

function populateFilterSuppliers() {
    const select = document.getElementById('filter-compras-supplier');
    if (!select) return;
    const currentVal = select.value;
    select.innerHTML = '<option value="">-- Todos --</option>';
    
    const supplierSet = new Set();
    if (typeof allPurchaseOrders !== 'undefined' && allPurchaseOrders) {
        allPurchaseOrders.forEach(o => {
            if (o.proveedor && o.proveedor !== 'N/A') supplierSet.add(o.proveedor);
        });
    }
    if (typeof allStockEntries !== 'undefined' && allStockEntries) {
        allStockEntries.forEach(e => {
            if (e.proveedor && e.proveedor !== 'N/A') supplierSet.add(e.proveedor);
        });
    }
    
    const suppliers = Array.from(supplierSet).sort();
    suppliers.forEach(s => {
        const option = document.createElement('option');
        option.value = s;
        option.innerText = s;
        select.appendChild(option);
    });
    
    if (suppliers.includes(currentVal)) {
        select.value = currentVal;
    }
}

document.getElementById('filter-compras-supplier')?.addEventListener('change', applyComprasFilter);

function applyComprasFilter() {
    const supplier = document.getElementById('filter-compras-supplier')?.value;
    
    let filteredOrders = allPurchaseOrders;
    if (supplier) {
        filteredOrders = allPurchaseOrders.filter(o => o.proveedor === supplier);
    }
    renderOrdersTable(filteredOrders);
    
    let filteredEntries = allStockEntries;
    if (supplier) {
        // En entradas directas puede no haber proveedor, verificamos si existe.
        filteredEntries = allStockEntries.filter(e => e.proveedor === supplier);
    }
    renderEntriesTable(filteredEntries);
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
        
        let actions = `
            <button class="action-btn-primary" onclick="viewPurchaseOrder(${po.id})" style="padding: 2px 6px; font-size: 11px; margin-right: 5px;" title="Ver Detalle"><i class="fa-solid fa-eye"></i></button>
        `;
        if (po.estado === 'POR APROBACION') {
            actions += `
                <button class="action-btn-primary" onclick="aprobarOC(${po.id})" style="padding: 2px 6px; font-size: 11px; background: #10b981; margin-right: 5px;">Aprobar</button>
                <button class="action-btn-danger" onclick="anularOC(${po.id})" style="padding: 2px 6px; font-size: 11px; margin: 0; background: var(--danger-gradient);">Anular</button>
            `;
        } else if (po.estado === 'APROBADA') {
            actions += `
                <button class="action-btn-primary" onclick="recibirOC(${po.id})" style="padding: 2px 6px; font-size: 11px; background: var(--secondary-gradient); margin: 0;">Recibir</button>
            `;
        } else if (po.estado === 'PARCIAL') {
            actions += `
                <button class="action-btn-primary" onclick="completarOC(${po.id})" style="padding: 2px 6px; font-size: 11px; background: #6366f1; margin: 0;" title="Finalizar Orden (Incompleta)">Finalizar</button>
            `;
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

// Logic for Viewing Purchase Order Details
window.viewPurchaseOrder = async (id) => {
    try {
        const response = await apiFetch(`/compras/ordenes/${id}`);
        if (response.ok) {
            const data = await response.json();
            const header = data.header;
            const items = data.items;
            
            document.getElementById('view-po-id').innerText = `OC-${header.id}`;
            document.getElementById('view-po-provider').innerText = header.razon_social;
            document.getElementById('view-po-nit').innerText = `NIT: ${header.nit}`;
            document.getElementById('view-po-date').innerText = new Date(header.fecha_orden).toLocaleDateString();
            document.getElementById('view-po-delivery').innerText = header.fecha_entrega ? new Date(header.fecha_entrega).toLocaleDateString() : 'N/A';
            document.getElementById('view-po-status').innerText = header.estado;
            document.getElementById('view-po-total').innerText = header.total_neto.toLocaleString();
            
            const tbody = document.getElementById('view-po-items-table');
            tbody.innerHTML = '';
            items.forEach(it => {
                const tr = document.createElement('tr');
                const nombreProd = it.nombre || 'Producto Eliminado/Desconocido';
                const skuProd = it.sku || 'N/A';

            const colorProd = it.color || 'N/A';
            const tallaProd = it.talla || 'N/A';
            tr.innerHTML = `
                <td>
                    <div style="display:flex; flex-direction:column; gap:4px;">
                        <span>${nombreProd}</span>
                        <small style="color:var(--text-muted); font-size:11px;">Var: <strong style="color:var(--text-main)">${colorProd}</strong> | Tamaño: <strong style="color:var(--text-main)">${tallaProd}</strong></small>
                    </div>
                </td>
                    <td><span style="font-size: 11px; color: var(--text-muted);">${skuProd}</span></td>
<td style="text-align: right;">
    <div style="font-size: 13px; font-weight: 600;" title="Pedido">P: ${it.cantidad}</div>
    <div style="font-size: 11px; color: #10b981;" title="Entregado">E: ${it.cantidad_recibida || 0}</div>
    <div style="font-size: 11px; color: #f43f5e;" title="Pendiente">P: ${(it.cantidad) - (it.cantidad_recibida || 0)}</div>
</td>
                    <td style="text-align: right;">$ ${it.precio_unitario.toLocaleString()}</td>
                    <td style="text-align: right;">$ ${it.valor_iva.toLocaleString()} <span style="font-size: 10px; color: var(--text-muted);">(${it.porcentaje_iva}%)</span></td>
                    <td style="text-align: right; font-weight: 700; color: var(--primary);">$ ${it.total_linea.toLocaleString()}</td>
                `;
                tbody.appendChild(tr);
            });
            
            document.getElementById('modal-view-po-overlay').classList.add('active');
        } else {
            alert('Error al obtener los detalles de la OC');
        }
    } catch (e) {
        console.error('Error visualizando OC:', e);
        alert('Error de conexión al obtener detalles');
    }
};

document.getElementById('btn-close-view-po-modal').addEventListener('click', () => {
    document.getElementById('modal-view-po-overlay').classList.remove('active');
});

async function loadStockEntries() {
    try {
        const response = await apiFetch('/compras/entradas');
        if (response.ok) {
            allStockEntries = await response.json();
            applyComprasFilter();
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
        tbody.innerHTML = '<tr><td colspan="8" style="text-align: center;">No hay entradas de almacén registradas.</td></tr>';
        return;
    }

    entries.forEach(ent => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><strong>ENT-${ent.id}</strong></td>
            <td>${ent.id_orden_compra ? `OC-${ent.id_orden_compra}` : 'Directa'}</td>
            <td>${ent.proveedor || 'N/A'}</td>
            <td>${new Date(ent.fecha_entrada).toLocaleString()}</td>
            <td>${ent.numero_factura_prov || '-'}</td>
            <td><strong>$ ${ent.total_neto.toLocaleString()}</strong></td>
            <td>${ent.usuario_recibe}</td>
            <td>
                <button class="action-btn-primary" onclick="viewStockEntry(${ent.id})" style="padding: 2px 6px; font-size: 11px;" title="Ver Detalle"><i class="fa-solid fa-eye"></i></button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// Logic for Viewing Stock Entry Details
window.viewStockEntry = async (id) => {
    try {
        const response = await apiFetch(`/compras/entradas/${id}`);
        if (response.ok) {
            const data = await response.json();
            const header = data.header;
            const items = data.items;
            
            document.getElementById('view-entry-id').innerText = `ENT-${header.id}`;
            document.getElementById('view-entry-po').innerText = header.id_orden_compra ? `OC-${header.id_orden_compra}` : 'Ingreso Directo';
            document.getElementById('view-entry-invoice').innerText = header.numero_factura_prov;
            document.getElementById('view-entry-date').innerText = new Date(header.fecha_entrada).toLocaleString();
            document.getElementById('view-entry-user').innerText = header.usuario_recibe;
            document.getElementById('view-entry-total').innerText = header.total_neto.toLocaleString();
            document.getElementById('view-entry-obs').innerText = header.observaciones || 'Sin observaciones.';
            
            const tbody = document.getElementById('view-entry-items-table');
            tbody.innerHTML = '';
            items.forEach(it => {
                const tr = document.createElement('tr');
                const nombreProd = it.nombre || 'Producto Eliminado/Desconocido';
                const skuProd = it.sku || 'N/A';

            const colorProd = it.color || 'N/A';
            const tallaProd = it.talla || 'N/A';
            tr.innerHTML = `
                <td>
                    <div style="display:flex; flex-direction:column; gap:4px;">
                        <span>${nombreProd}</span>
                        <small style="color:var(--text-muted); font-size:11px;">Color: <strong style="color:var(--text-main)">${colorProd}</strong> | Talla: <strong style="color:var(--text-main)">${tallaProd}</strong></small>
                    </div>
                </td>
                    <td><span style="font-size: 11px; color: var(--text-muted);">${skuProd}</span></td>
                    <td style="text-align: right; font-weight: 600;">${it.cantidad_recibida}</td>
                    <td style="text-align: right;">$ ${it.precio_entrada.toLocaleString()}</td>
                    <td style="text-align: right; font-weight: 700; color: var(--primary);">$ ${it.total_linea.toLocaleString()}</td>
                `;
                tbody.appendChild(tr);
            });
            
            document.getElementById('modal-view-entry-overlay').classList.add('active');
        } else {
            alert('Error al obtener los detalles de la Entrada de Almacén');
        }
    } catch (e) {
        console.error('Error visualizando Entrada:', e);
        alert('Error de conexión al obtener detalles');
    }
};

document.getElementById('btn-close-view-entry-modal').addEventListener('click', () => {
    document.getElementById('modal-view-entry-overlay').classList.remove('active');
});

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


window.completarOC = async (id) => {
    if (!confirm('¿Estás seguro de finalizar esta orden? Las cantidades faltantes no se recibirán y la orden se dará por completada.')) return;
    try {
        const response = await apiFetch(`/compras/ordenes/${id}/completar`, { method: 'POST' });
        if (response.ok) {
            alert('Orden completada.');
            loadPurchaseOrders();
            loadInventoryMatrix();
        } else {
            const err = await response.json();
            alert('Error: ' + err.detail);
        }
    } catch (e) {
        console.error("Error al completar OC:", e);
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
    document.getElementById('btn-show-reports').classList.remove('active');
    document.getElementById('view-compras-orders').style.display = 'block';
    document.getElementById('view-compras-entries').style.display = 'none';
    document.getElementById('view-compras-reports').style.display = 'none';
});

// Toggles de Inventario
if (document.getElementById('btn-show-inv-table')) {
    document.getElementById('btn-show-inv-table').addEventListener('click', () => {
        document.getElementById('btn-show-inv-table').classList.add('active');
        document.getElementById('btn-show-inv-reports').classList.remove('active');
        document.getElementById('btn-show-inv-adjustments').classList.remove('active');
        document.getElementById('btn-show-inv-traslados').classList.remove('active');
        document.getElementById('view-inv-table').style.display = 'block';
        document.getElementById('view-inv-reports').style.display = 'none';
        document.getElementById('view-inv-adjustments').style.display = 'none';
        document.getElementById('view-inv-traslados').style.display = 'none';
    });

    document.getElementById('btn-show-inv-reports').addEventListener('click', () => {
        document.getElementById('btn-show-inv-reports').classList.add('active');
        document.getElementById('btn-show-inv-table').classList.remove('active');
        document.getElementById('btn-show-inv-adjustments').classList.remove('active');
        document.getElementById('btn-show-inv-traslados').classList.remove('active');
        document.getElementById('view-inv-reports').style.display = 'block';
        document.getElementById('view-inv-table').style.display = 'none';
        document.getElementById('view-inv-adjustments').style.display = 'none';
        document.getElementById('view-inv-traslados').style.display = 'none';
    });

    document.getElementById('btn-show-inv-adjustments').addEventListener('click', () => {
        document.getElementById('btn-show-inv-adjustments').classList.add('active');
        document.getElementById('btn-show-inv-table').classList.remove('active');
        document.getElementById('btn-show-inv-reports').classList.remove('active');
        document.getElementById('btn-show-inv-traslados').classList.remove('active');
        document.getElementById('view-inv-adjustments').style.display = 'block';
        document.getElementById('view-inv-table').style.display = 'none';
        document.getElementById('view-inv-reports').style.display = 'none';
        document.getElementById('view-inv-traslados').style.display = 'none';
        loadAdjustments();
    });

    document.getElementById('btn-show-inv-traslados').addEventListener('click', () => {
        document.getElementById('btn-show-inv-traslados').classList.add('active');
        document.getElementById('btn-show-inv-table').classList.remove('active');
        document.getElementById('btn-show-inv-reports').classList.remove('active');
        document.getElementById('btn-show-inv-adjustments').classList.remove('active');
        document.getElementById('view-inv-traslados').style.display = 'block';
        document.getElementById('view-inv-table').style.display = 'none';
        document.getElementById('view-inv-reports').style.display = 'none';
        document.getElementById('view-inv-adjustments').style.display = 'none';
        loadTrasladosTab();
    });
}

document.getElementById('btn-show-entries').addEventListener('click', () => {
    document.getElementById('btn-show-entries').classList.add('active');
    document.getElementById('btn-show-orders').classList.remove('active');
    document.getElementById('btn-show-reports').classList.remove('active');
    document.getElementById('view-compras-entries').style.display = 'block';
    document.getElementById('view-compras-orders').style.display = 'none';
    document.getElementById('view-compras-reports').style.display = 'none';
});

document.getElementById('btn-show-reports').addEventListener('click', () => {
    document.getElementById('btn-show-reports').classList.add('active');
    document.getElementById('btn-show-orders').classList.remove('active');
    document.getElementById('btn-show-entries').classList.remove('active');
    document.getElementById('view-compras-reports').style.display = 'block';
    document.getElementById('view-compras-orders').style.display = 'none';
    document.getElementById('view-compras-entries').style.display = 'none';
});

// Funciones de Exportación a Excel
window.exportOrdersToExcel = () => {
    if (!allPurchaseOrders || allPurchaseOrders.length === 0) {
        alert("No hay datos de Órdenes de Compra para exportar.");
        return;
    }
    const ws = XLSX.utils.json_to_sheet(allPurchaseOrders.map(o => ({
        "OC #": o.id,
        "Proveedor": o.proveedor,
        "Fecha Orden": new Date(o.fecha_orden).toLocaleString(),
        "Fecha Entrega": o.fecha_entrega || 'N/A',
        "Total Neto": o.total_neto,
        "Estado": o.estado
    })));
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Ordenes_Compra");
    XLSX.writeFile(wb, "Reporte_Ordenes_Compra.xlsx");
};

window.exportInventoryDetailToExcel = () => {
    if (!products || products.length === 0) {
        alert("No hay datos de Inventario para exportar.");
        return;
    }
    const ws = XLSX.utils.json_to_sheet(products.map(p => ({
        "SKU / Cod.": p.sku || 'N/A',
        "Referencia": p.referencia || 'N/A',
        "Nombre": p.nombre || 'N/A',
        "Línea": p.linea || 'N/A',
        "Marca": p.sub_linea || 'N/A',
        "Color": p.color || p.ext_1 || 'N/A',
        "Talla": p.talla || p.ext_2 || 'N/A',
        "Precio Venta": p.precio_venta || 0,
        "Stock Actual": p.stock_actual || 0,
        "Estado": p.activo ? 'Activo' : 'Inactivo'
    })));
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Inventario_Detallado");
    XLSX.writeFile(wb, "Reporte_Inventario_Detallado.xlsx");
};

window.exportEntriesToExcel = () => {
    if (!allStockEntries || allStockEntries.length === 0) {
        alert("No hay datos de Entradas de Almacén para exportar.");
        return;
    }
    const ws = XLSX.utils.json_to_sheet(allStockEntries.map(e => ({
        "Entrada #": e.id,
        "OC Ref #": e.id_orden_compra ? `OC-${e.id_orden_compra}` : 'Directa',
        "Proveedor": e.proveedor || 'N/A',
        "Fecha Entrada": new Date(e.fecha_entrada).toLocaleString(),
        "Factura Prov": e.numero_factura_prov || 'N/A',
        "Total Neto": e.total_neto,
        "Recibido Por": e.usuario_recibe
    })));
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Entradas_Almacen");
    XLSX.writeFile(wb, "Reporte_Entradas_Almacen.xlsx");
};

window.exportOrdersDetailToExcel = async () => {
    try {
        const response = await apiFetch('/compras/informes/ordenes_detallado');
        if (!response.ok) throw new Error("Error fetching detailed orders");
        const data = await response.json();
        if (!data || data.length === 0) {
            alert("No hay datos de detalles para exportar.");
            return;
        }
        
        const ws = XLSX.utils.json_to_sheet(data.map(d => ({
            "OC #": d.OC_Num,
            "Proveedor": d.Proveedor,
            "Fecha Orden": new Date(d.fecha_orden).toLocaleString(),
            "Estado": d.estado,
            "SKU": d.sku,
            "Producto": d.nombre,
            "Color": d.color || '',
            "Talla": d.talla || '',
            "Cant. Solicitada": d.cantidad,
            "Cant. Recibida": d.cantidad_recibida,
            "Precio Unit.": d.precio_unitario,
            "IVA %": d.porcentaje_iva,
            "Total Línea": d.total_linea
        })));
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "OC_Detallado");
        XLSX.writeFile(wb, "Reporte_OC_Detallado.xlsx");
    } catch (error) {
        console.error("Error exporting orders detail:", error);
        alert("Error generando reporte: " + error.message);
    }
};

window.exportEntriesDetailToExcel = async () => {
    try {
        const response = await apiFetch('/compras/informes/entradas_detallado');
        if (!response.ok) throw new Error("Error fetching detailed entries");
        const data = await response.json();
        if (!data || data.length === 0) {
            alert("No hay datos de detalles para exportar.");
            return;
        }
        
        const ws = XLSX.utils.json_to_sheet(data.map(d => ({
            "Entrada #": d.Entrada_Num,
            "OC Ref #": d.OC_Ref ? `OC-${d.OC_Ref}` : 'Directa',
            "Proveedor": d.Proveedor || 'N/A',
            "Fecha Entrada": new Date(d.fecha_entrada).toLocaleString(),
            "Factura Prov": d.numero_factura_prov || 'N/A',
            "SKU": d.sku,
            "Producto": d.nombre,
            "Color": d.color || '',
            "Talla": d.talla || '',
            "Cant. Ingresada": d.cantidad_recibida,
            "Costo Unit.": d.precio_entrada,
            "Total Línea": d.total_linea
        })));
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "ENT_Detallado");
        XLSX.writeFile(wb, "Reporte_ENT_Detallado.xlsx");
    } catch (error) {
        console.error("Error exporting entries detail:", error);
        alert("Error generando reporte: " + error.message);
    }
};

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
    setupCascadingDropdowns('po-item-');
}

function setupCascadingDropdowns(prefix) {
    const refSelect = document.getElementById(`${prefix}ref`);
    const colorSelect = document.getElementById(`${prefix}color`);
    const tallaSelect = document.getElementById(`${prefix}size`);
    
    if (!refSelect || !colorSelect || !tallaSelect) return;
    
    // Rellenar referencias únicas
    const uniqueRefs = [...new Set(products.map(p => p.referencia))].filter(Boolean);
    refSelect.innerHTML = '<option value="">Sel. Ref</option>';
    uniqueRefs.forEach(ref => {
        const option = document.createElement('option');
        option.value = ref;
        option.innerText = ref;
        refSelect.appendChild(option);
    });

    colorSelect.innerHTML = '<option value="">Sel. Variante</option>';
    tallaSelect.innerHTML = '<option value="">Sel. Medida</option>';

    refSelect.onchange = () => {
        const selectedRef = refSelect.value;
        colorSelect.innerHTML = '<option value="">Sel. Variante</option>';
        tallaSelect.innerHTML = '<option value="">Sel. Medida</option>';
        if (!selectedRef) return;
        
        const matchingProds = products.filter(p => p.referencia === selectedRef);
        const uniqueColors = [...new Set(matchingProds.map(p => p.color))].filter(Boolean);
        uniqueColors.forEach(color => {
            const option = document.createElement('option');
            option.value = color;
            option.innerText = color;
            colorSelect.appendChild(option);
        });
        if(uniqueColors.length === 1) {
            colorSelect.value = uniqueColors[0];
            colorSelect.dispatchEvent(new Event('change'));
        }
    };

    colorSelect.onchange = () => {
        const selectedRef = refSelect.value;
        const selectedColor = colorSelect.value;
        tallaSelect.innerHTML = '<option value="">Sel. Medida</option>';
        if (!selectedRef || !selectedColor) return;
        
        const matchingProds = products.filter(p => p.referencia === selectedRef && p.color === selectedColor);
        const uniqueTallas = [...new Set(matchingProds.map(p => p.talla))].filter(Boolean);
        uniqueTallas.forEach(talla => {
            const option = document.createElement('option');
            option.value = talla;
            option.innerText = talla;
            tallaSelect.appendChild(option);
        });
        if(uniqueTallas.length === 1) {
            tallaSelect.value = uniqueTallas[0];
        }
    };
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
    const ref = document.getElementById('po-item-ref').value;
    const color = document.getElementById('po-item-color').value;
    const talla = document.getElementById('po-item-size').value;
    const qtyInput = document.getElementById('po-item-qty');
    const costInput = document.getElementById('po-item-cost');
    
    const selectedProd = products.find(p => p.referencia === ref && p.color === color && p.talla == talla);
    const id_producto = selectedProd ? selectedProd.id : 0;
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
        const iva_prod = selectedProd.porcentaje_iva || 0;
        poLines.push({ id_producto, cantidad, precio_unitario, porcentaje_iva: iva_prod });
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
            const approved = orders.filter(o => o.estado === 'APROBADA' || o.estado === 'PARCIAL');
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
        const prodName = line.nombre || (prod ? prod.nombre : `Producto ID ${line.id_producto}`);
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
        
        let qtyCol = `<td>${line.cantidad_recibida}</td>`;
        if (isPoBound) {
            qtyCol = `<td>
                <input type="number" 
                       class="modern-input" 
                       style="width: 70px; padding: 4px; text-align: center;" 
                       min="0" 
                       max="${line.max_pendiente || line.cantidad_recibida}" 
                       value="${line.cantidad_recibida}" 
                       onchange="updateEntryQty(${index}, this.value)"
                >
            </td>`;
        }
        
        tr.innerHTML = `
            <td>${prodName}</td>
            ${qtyCol}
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

window.updateEntryQty = (index, newVal) => {
    let val = parseFloat(newVal);
    if (isNaN(val) || val < 0) val = 0;
    const maxVal = entryLines[index].max_pendiente;
    if (maxVal !== undefined && val > maxVal) {
        val = maxVal;
        alert(`No puedes recibir más de lo pendiente (${maxVal}).`);
    }
    entryLines[index].cantidad_recibida = val;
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
                const recibida = it.cantidad_recibida || 0;
                const pendiente = it.cantidad - recibida;
                return {
                    id_producto: it.id_producto || 0,
                    nombre: `${it.nombre || `Producto ID ${it.id_producto}`} - ${it.color && it.color !== 'N/A' ? it.color : ''} ${it.talla && it.talla !== 'N/A' ? 'T' + it.talla : ''}`.trim().replace(/ -$/, ''),
                    cantidad_recibida: pendiente,
                    max_pendiente: pendiente,
                    precio_entrada: it.precio_unitario
                };
            }).filter(it => it.id_producto > 0 && it.cantidad_recibida > 0);
            
            if (entryLines.length === 0) {
                alert("La orden de compra seleccionada ya ha sido recibida en su totalidad.");
                e.target.value = "";
                document.getElementById('entry-po-ref').dispatchEvent(new Event('change'));
                return;
            }
            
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
            loadProducts(true);
                loadInventoryMatrix();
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
            <td><span class="badge badge-role">${u.rol}</span></td>
            <td><span class="badge ${u.activo ? 'badge-active' : 'badge-inactive'}">${u.activo ? 'ACTIVO' : 'INACTIVO'}</span></td>
            <td class="admin-only-col">
                <div style="display:flex; gap: 8px;">
                    <button class="action-btn-primary" onclick="editarUsuario(${u.id}, '${u.username}', '${u.nombre}', '${u.rol}')" title="Editar" style="margin: 0; padding: 4px 8px; font-size: 12px;">
                        <i class="fa-solid fa-pen"></i>
                    </button>
                    ${deleteButton}
                </div>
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

document.getElementById('form-add-user-inner').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('user-id').value;
    const username = document.getElementById('user-username').value;
    const password = document.getElementById('user-password').value;
    const nombre = document.getElementById('user-fullname').value;
    const rol = document.getElementById('user-role').value;
    
    if (!id && password.length < 4) {
        alert('La contraseña debe tener al menos 4 caracteres.');
        return;
    }
    
    try {
        let url = '/usuarios';
        let method = 'POST';
        let body = { username, password, nombre, rol };

        if (id) {
            url = `/usuarios/${id}`;
            method = 'PUT';
            body = { username, password, nombre, rol, activo: true };
        }

        const response = await apiFetch(url, {
            method: method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        
        if (response.ok) {
            alert('Usuario asesor guardado con éxito.');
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

// Edit function for Users
window.editarUsuario = (id, username, nombre, rol) => {
    document.getElementById('user-id').value = id;
    document.getElementById('user-username').value = username;
    document.getElementById('user-password').value = '';
    document.getElementById('user-password').placeholder = 'Dejar vacío para no cambiar';
    document.getElementById('user-password').removeAttribute('required');
    document.getElementById('user-fullname').value = nombre;
    document.getElementById('user-role').value = rol;
    document.getElementById('modal-user-title').textContent = 'Editar Usuario';
    document.getElementById('modal-add-user-overlay').classList.add('active');
};

document.getElementById('btn-add-user').addEventListener('click', () => {
    document.getElementById('form-add-user-inner').reset();
    document.getElementById('user-id').value = '';
    document.getElementById('user-password').setAttribute('required', 'true');
    document.getElementById('user-password').placeholder = 'Mínimo 4 caracteres';
    document.getElementById('modal-user-title').textContent = 'Registrar Nuevo Usuario / Asesor';
    document.getElementById('modal-add-user-overlay').classList.add('active');
});

const closeUserModal = () => {
    document.getElementById('modal-add-user-overlay').classList.remove('active');
};
document.getElementById('btn-close-user-modal').addEventListener('click', closeUserModal);
document.getElementById('btn-cancel-user').addEventListener('click', closeUserModal);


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

async function loadCajaMovimientosReport() {
    try {
        const response = await apiFetch('/reportes/caja_movimientos');
        if (response.ok) {
            const data = await response.json();
            const tbody = document.getElementById('report-movimientos-table-body');
            if (!tbody) return;
            tbody.innerHTML = '';

            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="5" style="text-align: center;">Sin registros de movimientos de caja.</td></tr>';
                return;
            }

            data.forEach(item => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${item.fecha}</td>
                    <td><strong style="color: ${item.tipo_movimiento === 'INGRESO' ? 'var(--success)' : 'var(--danger)'}">${item.tipo_movimiento}</strong></td>
                    <td><strong>$ ${item.monto.toLocaleString()}</strong></td>
                    <td>${item.concepto}</td>
                    <td>${item.usuario_nombre || 'N/A'}</td>
                `;
                tbody.appendChild(tr);
            });
        }
    } catch (e) {
        console.error('Error al cargar reporte de movimientos de caja:', e);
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

// --- KARDEX (MOVIMIENTOS) ---
async function loadKardex(productId, productName, sku, stock) {
    document.getElementById('kardex-item-name').textContent = 'Producto: ' + productName;
    document.getElementById('kardex-item-sku').textContent = 'SKU: ' + sku;
    document.getElementById('kardex-item-stock').innerHTML = `<strong>Stock Actual:</strong> ${stock}`;
    
    document.getElementById('modal-kardex-overlay').classList.add('active');
    
    try {
        const response = await apiFetch(`/productos/${productId}/movimientos`);
        if (response.ok) {
            const data = await response.json();
            const tbody = document.getElementById('kardex-table-body');
            tbody.innerHTML = '';
            
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="8" style="text-align: center;">No hay movimientos registrados.</td></tr>';
                return;
            }
            
            data.forEach(mov => {
                const tr = document.createElement('tr');
                let colorClass = mov.tipo === 'ENTRADA' ? 'color: var(--success); font-weight: bold;' : 'color: var(--danger); font-weight: bold;';
                tr.innerHTML = `
                    <td>${new Date(mov.fecha).toLocaleString()}</td>
                    <td style="${colorClass}">${mov.tipo}</td>
                    <td>${mov.documento || '-'}</td>
                    <td>${mov.numero_doc || '-'}</td>
                    <td>${mov.cantidad}</td>
                    <td>$ ${mov.costo_unitario.toLocaleString()}</td>
                    <td><strong>${mov.saldo_cantidad}</strong></td>
                    <td>${mov.observaciones}</td>
                `;
                tbody.appendChild(tr);
            });
        }
    } catch (e) {
        alert('Error al cargar movimientos.');
    }
}

document.getElementById('btn-close-kardex-modal').addEventListener('click', () => {
    document.getElementById('modal-kardex-overlay').classList.remove('active');
});

// --- MAESTROS: DOCUMENTOS ---
async function loadDocumentos() {
    try {
        // Obtenemos ventas y compras
        const [resVentas, resEntradas] = await Promise.all([
            apiFetch('/ventas'),
            apiFetch('/compras/entradas')
        ]);
        
        let docs = [];
        if (resVentas.ok) {
            const ventas = await resVentas.json();
            ventas.forEach(v => {
                docs.push({
                    tipo: 'POS',
                    numero: `${v.prefijo}-${v.numero}`,
                    fecha: v.fecha,
                    tercero: v.cliente,
                    total: v.total,
                    info: `Estado DIAN: ${v.estado_dian}`
                });
            });
        }
        
        if (resEntradas.ok) {
            const entradas = await resEntradas.json();
            entradas.forEach(e => {
                docs.push({
                    tipo: 'ENT',
                    numero: e.numero_factura_prov || `ENT-${e.id}`,
                    fecha: e.fecha_entrada,
                    tercero: e.proveedor || 'Proveedor General',
                    total: e.total_neto || 0.0,
                    info: `OC Ref: ${e.id_orden_compra || 'Sin OC'}`
                });
            });
        }
        
        docs.sort((a, b) => new Date(b.fecha) - new Date(a.fecha));
        
        const tbody = document.getElementById('docs-table-body');
        if (!tbody) return;
        tbody.innerHTML = '';
        
        if (docs.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" style="text-align: center;">No hay documentos registrados.</td></tr>';
            return;
        }
        
        docs.forEach(doc => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><span class="badge badge-role">${doc.tipo}</span></td>
                <td><strong>${doc.numero}</strong></td>
                <td>${new Date(doc.fecha).toLocaleString()}</td>
                <td>${doc.tercero}</td>
                <td>
                    <div>$ ${doc.total.toLocaleString()}</div>
                    <div style="font-size: 11px; color: var(--text-muted);">${doc.info}</div>
                </td>
            `;
            tbody.appendChild(tr);
        });
        
    } catch (e) {
        console.error('Error al cargar documentos', e);
    }
}

// --- MAESTROS: CARACTERISTICAS ---
async function loadCaracteristicas() {
    try {
        const response = await apiFetch('/maestros/caracteristicas');
        if (response.ok) {
            const data = await response.json();
            document.getElementById('count-bodegas').textContent = `${data.bodegas.length} bodegas registradas`;
            document.getElementById('count-unidades').textContent = `${data.unidades.length} unidades registradas`;
            document.getElementById('count-sucursales').textContent = `${data.sucursales.length} sucursales registradas`;
        }
    } catch (e) {
        console.error('Error al cargar caracteristicas', e);
    }
}

// Cargar cosas extra cuando se cambian los tabs
const navItemsAppJS = document.querySelectorAll('.nav-item');
navItemsAppJS.forEach(item => {
    item.addEventListener('click', (e) => {
        const tabId = item.getAttribute('data-tab');
        if (tabId === 'documentos') {
            loadDocumentos();
        } else if (tabId === 'traslados') {
            loadTrasladosTab();
        } else if (tabId === 'caracteristicas') {
            loadCaracteristicas();
        } else if (tabId === 'nomina') {
            loadNominaTab();
        } else if (tabId === 'configuracion') {
            loadConfiguracionTab();
        }
    });
});


// --- FUNCIONES EXTRA (Edit & Delete) ---
window.desactivarCliente = async (id, isActive) => {
    const newState = !isActive;
    const action = newState ? 'activar' : 'inactivar';
    if (!confirm(`¿Estás seguro de ${action} este cliente?`)) return;
    try {
        const response = await apiFetch(`/clientes/${id}/estado`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ activo: newState })
        });
        if (response.ok) {
            alert(`Cliente ${action}do con éxito.`);
            if (typeof loadClientes === 'function') loadClientes();
            if (typeof loadCustomers === 'function') loadCustomers();
        } else {
            alert('Error al cambiar estado.');
        }
    } catch (e) {
        alert('Error de conexión.');
    }
};

window.editarCliente = (id, nit, nombre, telefono, email, ciudad, direccion, aceptacion) => {
    document.getElementById('customer-id').value = id;
    document.getElementById('customer-nit').value = nit;
    document.getElementById('customer-name').value = nombre;
    document.getElementById('customer-phone').value = telefono === 'null' || !telefono ? '' : telefono;
    document.getElementById('customer-email').value = email === 'null' || !email ? '' : email;
    document.getElementById('customer-city').value = ciudad === 'null' || !ciudad ? 'BOGOTA' : ciudad;
    document.getElementById('customer-address').value = direccion === 'null' || !direccion ? '' : direccion;
    document.getElementById('customer-habeas-data').checked = !!aceptacion;

    const userObj = JSON.parse(localStorage.getItem('gemaerp_user') || '{}');
    if (userObj.rol === 'ADMIN' && id !== 1) {
        document.getElementById('btn-anonymize-customer').style.display = 'block';
    } else {
        document.getElementById('btn-anonymize-customer').style.display = 'none';
    }

    document.getElementById('modal-customer-title').textContent = 'Editar Cliente';
    document.getElementById('modal-add-customer-overlay').classList.add('active');
};


window.desactivarProveedor = async (id, isActive) => {
    const newState = !isActive;
    const action = newState ? 'activar' : 'inactivar';
    if (!confirm(`¿Estás seguro de ${action} este proveedor?`)) return;
    try {
        const response = await apiFetch(`/proveedores/${id}/estado`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ activo: newState })
        });
        if (response.ok) {
            alert(`Proveedor ${action}do con éxito.`);
            if (typeof loadSuppliers === 'function') loadSuppliers();
        } else {
            alert('Error al cambiar estado.');
        }
    } catch (e) {
        alert('Error de conexión.');
    }
};

window.editarProveedor = (id) => {
    const p = allSuppliers.find(s => s.id === id);
    if (!p) return;

    document.getElementById('supplier-id').value = p.id;
    document.getElementById('supplier-type').value = p.tipo_persona || 'JURIDICA';
    document.getElementById('supplier-nit').value = p.nit || '';
    document.getElementById('supplier-dv').value = p.digito_verificacion || '0';
    document.getElementById('supplier-name').value = p.razon_social || '';
    document.getElementById('supplier-phone').value = p.telefono || '';
    document.getElementById('supplier-email').value = p.email || '';
    document.getElementById('supplier-address').value = p.direccion || '';
    document.getElementById('supplier-city').value = p.ciudad || 'BOGOTA';
    document.getElementById('supplier-leadtime').value = p.lead_time_dias || 3;
    document.getElementById('supplier-regimen').value = p.regimen_fiscal || 'NO RESPONSABLE';
    document.getElementById('supplier-payment-term').value = p.condicion_pago || 'CONTADO';
    document.getElementById('supplier-bank-name').value = p.banco_nombre || '';
    document.getElementById('supplier-bank-account-type').value = p.banco_tipo_cuenta || 'AHORROS';
    document.getElementById('supplier-bank-account-number').value = p.banco_numero_cuenta || '';

    document.getElementById('modal-supplier-title').textContent = 'Editar Proveedor';
    document.getElementById('modal-add-supplier-overlay').classList.add('active');
};

window.desactivarUsuario = async (id, isActive) => {
    const newState = !isActive;
    const action = newState ? 'activar' : 'inactivar';
    if (!confirm(`¿Estás seguro de ${action} este usuario?`)) return;
    // ... Implement if there's an endpoint.
    alert('Edición de estado de usuario desde tabla en desarrollo. Por favor usa la edición completa.');
};

// --- FUNCIONES EXTRA INVENTARIO ---
window.cambiarEstadoProducto = async (id, isActive) => {
    const newState = !isActive;
    const action = newState ? 'activar' : 'inactivar';
    if (!confirm(`¿Estás seguro de ${action} este producto?`)) return;
    try {
        const response = await apiFetch(`/productos/${id}/estado`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ activo: newState })
        });
        if (response.ok) {
            alert(`Producto ${action}do con éxito.`);
            if (typeof loadProducts === 'function') loadProducts();
                loadInventoryMatrix();
        } else {
            alert('Error al cambiar estado.');
        }
    } catch (e) {
        alert('Error de conexión.');
    }
};

window.desactivarProducto = window.cambiarEstadoProducto; // Override old delete function just in case


// POS HOLD TICKETS LOGIC
let holdTickets = JSON.parse(localStorage.getItem('pos_hold_tickets') || '[]');

document.getElementById('btn-hold-ticket')?.addEventListener('click', () => {
    if (cart.length === 0) return alert('El carrito está vacío.');
    const customerSelect = document.getElementById('cart-customer');
    const customerId = customerSelect ? customerSelect.value : '';
    const customerName = customerSelect && customerSelect.selectedIndex > -1 ? customerSelect.options[customerSelect.selectedIndex].text : 'CONSUMIDOR FINAL';
    
    const ticket = {
        id: Date.now(),
        date: new Date().toLocaleString(),
        customer: customerName,
        customerId: customerId,
        items: [...cart],
        total: cart.reduce((sum, item) => sum + (item.precio * item.qty), 0)
    };
    
    holdTickets.push(ticket);
    localStorage.setItem('pos_hold_tickets', JSON.stringify(holdTickets));
    
    cart = [];
    renderCart();
    alert('Ticket puesto en espera.');
});

document.getElementById('btn-resume-tickets')?.addEventListener('click', () => {
    const list = document.getElementById('hold-tickets-list');
    list.innerHTML = '';
    
    if (holdTickets.length === 0) {
        list.innerHTML = '<li style="text-align: center; color: var(--text-muted);">No hay tickets en espera</li>';
    } else {
        holdTickets.forEach(t => {
            list.innerHTML += `
                <li style="display: flex; justify-content: space-between; align-items: center; background: var(--bg-surface-hover); padding: 12px; border-radius: var(--radius-sm); border: 1px solid rgba(255,255,255,0.05);">
                    <div>
                        <strong style="display: block;">Cliente: ${t.customer}</strong>
                        <small style="color: var(--text-muted);">${t.date} | Items: ${t.items.length} | Total: $${t.total.toLocaleString()}</small>
                    </div>
                    <button class="action-btn-primary" onclick="resumeTicket(${t.id})" style="padding: 4px 12px;">Recuperar</button>
                </li>
            `;
        });
    }
    
    document.getElementById('modal-resume-overlay').classList.add('active');
});

document.getElementById('btn-close-resume-modal')?.addEventListener('click', () => {
    document.getElementById('modal-resume-overlay').classList.remove('active');
});

window.resumeTicket = (id) => {
    const idx = holdTickets.findIndex(t => t.id === id);
    if (idx > -1) {
        if (cart.length > 0) {
            if (!confirm('Tus items actuales en el carrito se borrarán. ¿Continuar?')) return;
        }
        const t = holdTickets[idx];
        const custSelect = document.getElementById('cart-customer');
        if (custSelect) custSelect.value = t.customerId || "";
        cart = [...t.items];
        holdTickets.splice(idx, 1);
        localStorage.setItem('pos_hold_tickets', JSON.stringify(holdTickets));
        renderCart();
        document.getElementById('modal-resume-overlay').classList.remove('active');
    }
};


// TRASLADOS LOGIC
let bodegasList = [];

async function loadBodegas() {
    try {
        const res = await apiFetch('/maestros/bodegas');
        if (res.ok) bodegasList = await res.json();
    } catch(e) {}
}

async function loadTrasladosTab() {
    await loadBodegas();
    const selectP = document.getElementById('traslado-producto');
    const selectO = document.getElementById('traslado-origen');
    const selectD = document.getElementById('traslado-destino');
    
    if(selectP && products.length > 0) {
        selectP.innerHTML = products.map(p => `<option value="${p.id}">${p.nombre} (${p.color} ${p.talla}) - Stock global: ${p.stock_actual}</option>`).join('');
    }
    if(selectO && bodegasList.length > 0) {
        selectO.innerHTML = bodegasList.map(b => `<option value="${b.id}">${b.nombre}</option>`).join('');
        selectD.innerHTML = bodegasList.map(b => `<option value="${b.id}">${b.nombre}</option>`).join('');
    }
}

document.getElementById('form-traslado')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
        id_producto: parseInt(document.getElementById('traslado-producto').value),
        id_bodega_origen: parseInt(document.getElementById('traslado-origen').value),
        id_bodega_destino: parseInt(document.getElementById('traslado-destino').value),
        cantidad: parseFloat(document.getElementById('traslado-cantidad').value),
        observaciones: document.getElementById('traslado-obs').value
    };
    
    try {
        const res = await apiFetch('/inventario/traslados', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        if(res.ok) {
            alert('Traslado realizado con éxito');
            document.getElementById('form-traslado').reset();
            loadProducts(true); // Refresh stock
        } else {
            const err = await res.json();
            alert('Error: ' + err.detail);
        }
    } catch(e) { alert('Error de red'); }
});


// ARQUEO DE CAJA
document.getElementById('btn-open-arqueo')?.addEventListener('click', () => {
    document.getElementById('modal-arqueo-overlay').classList.add('active');
});
document.getElementById('btn-close-arqueo')?.addEventListener('click', () => {
    document.getElementById('modal-arqueo-overlay').classList.remove('active');
});
document.getElementById('btn-confirm-arqueo')?.addEventListener('click', async () => {
    const monto = parseFloat(document.getElementById('arqueo-monto').value);
    const obs = document.getElementById('arqueo-obs').value;
    if (isNaN(monto) || monto < 0) return alert('Ingrese un monto válido');
    
    if(!confirm('¿Está seguro de cerrar la caja con este valor declarado? El sistema calculará los descuadres y bloqueará el POS hasta su próximo ingreso.')) return;
    
    try {
        const userStr = localStorage.getItem('gemaerp_user');
        const user = userStr ? JSON.parse(userStr) : null;
        const userId = user && user.id ? user.id : 1;
        
        // Fetch active turn state first to get id_caja_turno
        const stateRes = await apiFetch(`/ventas/caja/estado/${userId}?t=${Date.now()}`);
        if (!stateRes.ok) {
            alert('Error al verificar el estado de la caja');
            return;
        }
        const stateData = await stateRes.json();
        if (!stateData.abierta) {
            alert('No hay una caja abierta para este usuario.');
            return;
        }
        
        const payload = {
            id_caja_turno: stateData.id_turno,
            monto_declarado: monto,
            observaciones: obs || "Cierre desde Módulo de Arqueo"
        };
        
        const res = await apiFetch('/ventas/caja/cerrar', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        
        if(res.ok) {
            const data = await res.json();
            alert(data.message);
            document.getElementById('modal-arqueo-overlay').classList.remove('active');
            window.location.reload(); // Recargar para limpiar
        } else {
            const err = await res.json();
            alert('Error: ' + err.detail);
        }
    } catch(e) {
        alert('Error de red al intentar cerrar la caja.');
    }
});


// EVENT LISTENER: Limpiar carrito
document.getElementById('btn-clear-cart')?.addEventListener('click', () => {
    if(cart.length === 0) return;
    if(confirm('¿Estás seguro de que deseas limpiar todo el detalle de la venta actual?')) {
        cart = [];
        renderCart();
    }
});


// =====================================================================
// LÓGICA CAJA Y DEVOLUCIONES
// =====================================================================
let currentCajaTurnoId = null;

document.getElementById('btn-caja')?.addEventListener('click', async () => {
    const userStr = localStorage.getItem('gemaerp_user');
    if(!userStr) return;
    const user = JSON.parse(userStr);
    
    document.getElementById('modal-caja-overlay').classList.add('active');
    await cargarEstadoCaja(user.id);
});

document.getElementById('btn-close-caja-modal')?.addEventListener('click', () => {
    document.getElementById('modal-caja-overlay').classList.remove('active');
});

async function cargarEstadoCaja(userId) {
    const bodyEl = document.getElementById('caja-body');
    bodyEl.innerHTML = '<div style="text-align: center; padding: 20px;">Cargando...</div>';
    
    try {
        const res = await apiFetch(`/ventas/caja/estado/${userId}?t=${Date.now()}`);
        const data = await res.json();
        
        if(data.abierta) {
            currentCajaTurnoId = data.id_turno;
            
            // Desbloquear POS
            const posList = document.getElementById('pos-products-list');
            if (posList) {
                posList.style.pointerEvents = 'auto';
                posList.style.opacity = '1';
            }
            const btnCheckout = document.getElementById('btn-checkout');
            if (btnCheckout) {
                btnCheckout.disabled = false;
                btnCheckout.innerText = 'Pagar';
            }

            bodyEl.innerHTML = `
                <div style="background: var(--bg-surface-hover); padding: 16px; border-radius: var(--radius-md); margin-bottom: 16px;">
                    <h3 style="color: var(--success); margin-bottom: 12px;"><i class="fa-solid fa-lock-open"></i> Caja Abierta</h3>
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; font-size: 14px;">
                        <div>Base Inicial: <strong>$${data.monto_apertura.toLocaleString()}</strong></div>
                        <div>Fecha: <strong>${data.fecha_apertura}</strong></div>
                        <div style="color: var(--danger);">Egresos: <strong>$${data.egresos.toLocaleString()}</strong></div>
                        <div style="color: var(--success);">Ingresos Extra: <strong>$${data.ingresos.toLocaleString()}</strong></div>
                    </div>
                </div>
                
                <div style="border-top: 1px solid var(--border-color); padding-top: 16px; margin-bottom: 16px;">
                    <h4>Registrar Movimiento Menor</h4>
                    <div style="display:flex; gap: 8px; margin-top: 8px;">
                        <select id="caja-tipo-mov" class="modern-input" style="width: 120px;">
                            <option value="EGRESO">Egreso (Gasto)</option>
                            <option value="INGRESO">Ingreso (Entrada)</option>
                        </select>
                        <input type="number" id="caja-monto-mov" class="modern-input" placeholder="Monto $" style="width: 120px;">
                        <input type="text" id="caja-concepto-mov" class="modern-input" placeholder="Concepto (Ej: Agua)" style="flex:1;">
                        <button class="action-btn-primary" onclick="registrarMovimientoCaja(${userId})" style="padding: 0 12px;"><i class="fa-solid fa-save"></i></button>
                    </div>
                </div>
                
                <div id="caja-movimientos-container" style="margin-bottom: 16px; max-height: 150px; overflow-y: auto;">
                    <!-- Movimientos del turno cargados por JS -->
                </div>

                <div style="border-top: 1px solid var(--border-color); padding-top: 16px;">
                    <h4>Cerrar Turno (Arqueo Ciego)</h4>
                    <p style="font-size: 12px; color: var(--text-muted); margin-bottom: 8px;">Ingrese el efectivo total que hay físicamente en la caja ahora mismo.</p>
                    <div style="display:flex; gap: 8px; margin-top: 8px;">
                        <input type="number" id="caja-monto-cierre" class="modern-input" placeholder="Efectivo en Caja $" style="flex:1;">
                        <button class="action-btn-danger" onclick="cerrarCaja()" style="padding: 0 16px;"><i class="fa-solid fa-lock"></i> Cerrar Caja</button>
                    </div>
                </div>
            `;

            // Cargar movimientos
            try {
                const movRes = await apiFetch(`/ventas/caja/movimientos/${data.id_turno}?t=${Date.now()}`);
                const movData = await movRes.json();
                const container = document.getElementById('caja-movimientos-container');
                if(container) {
                    if(movData.length > 0) {
                        let rows = movData.map(m => `
                            <div style="display:flex; justify-content:space-between; font-size:12px; padding:4px 0; border-bottom:1px solid var(--border-color);">
                                <span>${m.fecha.split(' ')[1]} - ${m.concepto}</span>
                                <strong style="color: ${m.tipo_movimiento === 'INGRESO' ? 'var(--success)' : 'var(--danger)'}">
                                    ${m.tipo_movimiento === 'INGRESO' ? '+' : '-'}$${m.monto.toLocaleString()}
                                </strong>
                            </div>
                        `).join('');
                        container.innerHTML = `<strong style="font-size:13px;">Movimientos del Turno:</strong><br>${rows}`;
                    } else {
                        container.innerHTML = '<span style="font-size:12px; color:var(--text-muted);">No hay movimientos extra registrados en este turno.</span>';
                    }
                }
            } catch(e) {
                console.error("Error al cargar movimientos:", e);
            }
        } else {
            currentCajaTurnoId = null;
            
            // Bloquear POS
            const posList = document.getElementById('pos-products-list');
            if (posList) {
                posList.style.pointerEvents = 'none';
                posList.style.opacity = '0.5';
            }
            const btnCheckout = document.getElementById('btn-checkout');
            if (btnCheckout) {
                btnCheckout.disabled = true;
                btnCheckout.innerText = 'ABRA CAJA PARA FACTURAR';
            }

            bodyEl.innerHTML = `
                <div style="background: var(--bg-surface-hover); padding: 16px; border-radius: var(--radius-md); text-align: center;">
                    <h3 style="color: var(--danger); margin-bottom: 12px;"><i class="fa-solid fa-lock"></i> Caja Cerrada</h3>
                    <p style="margin-bottom: 16px; color: var(--text-muted);">Debe abrir turno para poder vender en POS.</p>
                    
                    <div style="display:flex; gap: 8px; justify-content: center; align-items: center;">
                        <label>Base Inicial Efectivo:</label>
                        <input type="number" id="caja-monto-apertura" class="modern-input" value="0" style="width: 150px;">
                        <button class="action-btn-primary" onclick="abrirCaja(${userId})" style="padding: 0 16px;"><i class="fa-solid fa-lock-open"></i> Abrir Caja</button>
                    </div>
                </div>
            `;
        }
    } catch(e) {
        bodyEl.innerHTML = '<div style="color:red; text-align:center;">Error de conexión.</div>';
    }
}

async function abrirCaja(userId) {
    const monto = parseFloat(document.getElementById('caja-monto-apertura').value) || 0;
    try {
        const res = await apiFetch('/ventas/caja/abrir', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({id_usuario: userId, monto_apertura: monto})
        });
        const data = await res.json();
        if(res.ok) {
            alert("Caja abierta con éxito.");
            cargarEstadoCaja(userId);
        } else {
            alert("Error: " + data.detail);
        }
    } catch(e) { alert("Error de red."); }
}

async function registrarMovimientoCaja(userId) {
    const tipo = document.getElementById('caja-tipo-mov').value;
    const monto = parseFloat(document.getElementById('caja-monto-mov').value) || 0;
    const concepto = document.getElementById('caja-concepto-mov').value;
    
    if(monto <= 0 || !concepto) return alert("Ingrese un monto válido y un concepto.");
    
    try {
        const res = await apiFetch('/ventas/caja/movimiento', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                id_caja_turno: currentCajaTurnoId,
                id_usuario: userId,
                tipo_movimiento: tipo,
                monto: monto,
                concepto: concepto
            })
        });
        const data = await res.json();
        if(res.ok) {
            alert(data.message);
            cargarEstadoCaja(userId);
        } else {
            alert("Error: " + data.detail);
        }
    } catch(e) { alert("Error de red."); }
}

async function cerrarCaja() {
    const monto = document.getElementById('caja-monto-cierre').value;
    if(monto === '') return alert("Ingrese el efectivo físico total de la caja.");
    
    try {
        const res = await apiFetch('/ventas/caja/cerrar', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                id_caja_turno: currentCajaTurnoId,
                monto_declarado: parseFloat(monto),
                observaciones: "Cierre Manual GUI"
            })
        });
        const data = await res.json();
        if(res.ok) {
            alert(data.message); // Muestra el mensaje con el descuadre!
            document.getElementById('modal-caja-overlay').classList.remove('active');
        } else {
            alert("Error: " + data.detail);
        }
    } catch(e) { alert("Error de red."); }
}

// =====================================================================
// DEVOLUCIONES
// =====================================================================
let devItemsFactura = [];
let devVentaId = null;

async function abrirModalDevolucion(idVenta) {
    devVentaId = idVenta;
    document.getElementById('dev-factura-id').innerText = "#" + idVenta;
    const tbody = document.getElementById('devolucion-items-body');
    tbody.innerHTML = '<tr><td colspan="4" style="text-align:center;">Cargando detalles...</td></tr>';
    document.getElementById('dev-motivo').value = '';
    
    document.getElementById('modal-devolucion-overlay').classList.add('active');
    
    try {
        const res = await apiFetch(`/ventas/${idVenta}/detalle`);
        if(!res.ok) throw new Error("No se pudo cargar");
        const detalles = await res.json();
        devItemsFactura = detalles;
        
        tbody.innerHTML = '';
        detalles.forEach((d, idx) => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong>${d.referencia}</strong><br><small>${d.nombre}</small></td>
                <td><span class="badge" style="background: var(--bg-main); color: var(--text-main);">${d.ext_1 || 'Unico'} / ${d.ext_2 || 'Unica'}</span></td>
                <td>${d.cantidad}</td>
                <td>
                    <input type="number" id="dev-qty-${idx}" class="modern-input" style="width: 80px;" min="0" max="${d.cantidad}" value="0">
                </td>
            `;
            tbody.appendChild(tr);
        });
        
    } catch(e) {
        tbody.innerHTML = '<tr><td colspan="4" style="text-align:center; color:red;">Error al cargar detalle.</td></tr>';
    }
}

document.getElementById('btn-close-devolucion-modal')?.addEventListener('click', () => {
    document.getElementById('modal-devolucion-overlay').classList.remove('active');
});
document.getElementById('btn-cancel-devolucion')?.addEventListener('click', () => {
    document.getElementById('modal-devolucion-overlay').classList.remove('active');
});

document.getElementById('btn-confirm-devolucion')?.addEventListener('click', async () => {
    const motivo = document.getElementById('dev-motivo').value;
    if(!motivo) return alert("Debe ingresar un motivo para la devolución.");
    
    const items_a_devolver = [];
    devItemsFactura.forEach((d, idx) => {
        const devQty = parseFloat(document.getElementById(`dev-qty-${idx}`).value) || 0;
        if(devQty > 0) {
            items_a_devolver.push({
                id_producto: d.id_producto,
                cantidad: devQty,
                precio_unitario: d.precio_unitario,
                ext_1: d.ext_1,
                ext_2: d.ext_2
            });
        }
    });
    
    if(items_a_devolver.length === 0) return alert("No ha seleccionado ninguna cantidad para devolver.");
    
    const userStr = localStorage.getItem('gemaerp_user');
    const userId = JSON.parse(userStr).id;
    
    try {
        const res = await apiFetch(`/ventas/${devVentaId}/devolucion`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                id_usuario: userId,
                motivo: motivo,
                items: items_a_devolver
            })
        });
        const data = await res.json();
        if(res.ok) {
            alert(data.message);
            document.getElementById('modal-devolucion-overlay').classList.remove('active');
            loadSalesHistory(); // Recargar historial de ventas
            loadProducts(true); // Recargar kardex/inventario
        } else {
            alert("Error: " + data.detail);
        }
    } catch(e) {
        alert("Error de red al procesar devolución.");
    }
});


// TOGGLE SIDEBAR
document.getElementById('btn-toggle-sidebar')?.addEventListener('click', () => {
    document.querySelector('.app-container').classList.toggle('collapsed');
});

// Auto-collapse sidebar on mobile devices when page loads
if (window.innerWidth <= 768) {
    document.querySelector('.app-container').classList.add('collapsed');
}



// COLLAPSE ON ARROW CLICK
document.getElementById('btn-close-sidebar-arrow')?.addEventListener('click', () => {
    document.querySelector('.app-container').classList.add('collapsed');
});

// COLLAPSE ON CLICK OUTSIDE (MOBILE ONLY)
document.addEventListener('click', (e) => {
    if (window.innerWidth <= 768) {
        const sidebar = document.querySelector('.sidebar');
        const toggleBtn = document.getElementById('btn-toggle-sidebar');
        const container = document.querySelector('.app-container');
        
        // Si la sidebar no está colapsada (está abierta)
        if (!container.classList.contains('collapsed')) {
            // Y el clic no fue dentro de la sidebar ni en el botón hamburguesa
            if (!sidebar.contains(e.target) && (!toggleBtn || !toggleBtn.contains(e.target))) {
                container.classList.add('collapsed');
            }
        }
    }
});


// =========================================================
// LOGICA DE FILTROS EN CASCADA PARA MOVILES (POS)
// =========================================================
function setupMobileWizard() {

    const btnToggle = document.getElementById('btn-toggle-advanced');
    const advancedPanel = document.getElementById('advanced-filters-panel');
    
    if (btnToggle && advancedPanel) {
        btnToggle.onclick = () => {
            if (advancedPanel.style.display === 'none') {
                advancedPanel.style.display = 'block';
                btnToggle.classList.add('active');
            } else {
                advancedPanel.style.display = 'none';
                btnToggle.classList.remove('active');
            }
        };
    }

    const containers = {
        cat: document.getElementById('pill-container-cat'),
        brand: document.getElementById('pill-container-brand'),
        ref: document.getElementById('pill-container-ref'),
        color: document.getElementById('pill-container-color'),
        size: document.getElementById('pill-container-size')
    };

    const state = {
        cat: '',
        brand: '',
        ref: '',
        color: '',
        size: ''
    };

    // Main Category Buttons


    function getFilteredProducts(excludeKey = null) {
        return products.filter(p => {
            const t = (p.tipo_item || 'PRODUCTO').toUpperCase();
            if (t === 'MATERIA_PRIMA' || t === 'SEMI_ELABORADO') return false;
            if (excludeKey !== 'cat' && state.cat && (p.linea||'').toUpperCase() !== state.cat && state.cat !== 'ALL') return false;
            if (excludeKey !== 'brand' && state.brand && (p.sub_linea||'GENERAL').toUpperCase() !== state.brand) return false;
            if (excludeKey !== 'ref' && state.ref && p.referencia !== state.ref) return false;
            if (excludeKey !== 'color' && state.color && (p.color||'').toUpperCase() !== state.color) return false;
            if (excludeKey !== 'size' && state.size && p.talla != state.size) return false;
            return true;
        });
    }

    function renderPills(container, optionsArray, activeValue, stateKey) {
        if (!container) return;
        container.innerHTML = '';
        
        const btnAll = document.createElement('button');
        btnAll.className = `filter-btn ${!activeValue ? 'active' : ''}`;
        btnAll.textContent = 'Todos';
        btnAll.onclick = () => {
            state[stateKey] = '';
            updateDropdownOptions();
        };
        container.appendChild(btnAll);

        optionsArray.forEach(optVal => {
            if (!optVal) return;
            const btn = document.createElement('button');
            btn.className = `filter-btn ${optVal === activeValue ? 'active' : ''}`;
            btn.textContent = optVal;
            btn.onclick = () => {
                state[stateKey] = optVal;
                updateDropdownOptions();
            };
            container.appendChild(btn);
        });
    }

    function updateDropdownOptions() {
        const fullyFiltered = getFilteredProducts();
        
        // Always render catalog with whatever filters are applied
        renderCatalog(fullyFiltered);

        const catProducts = getFilteredProducts('cat');
        const cats = [...new Set(catProducts.map(p => (p.linea||'').toUpperCase()))].sort();
        renderPills(containers.cat, cats, state.cat, 'cat');

        const brandProducts = getFilteredProducts('brand');
        const brands = [...new Set(brandProducts.map(p => (p.sub_linea||'GENERAL').toUpperCase()))].sort();
        renderPills(containers.brand, brands, state.brand, 'brand');

        const refProducts = getFilteredProducts('ref');
        const refs = [...new Set(refProducts.map(p => p.referencia))].sort();
        renderPills(containers.ref, refs, state.ref, 'ref');

        const colorProducts = getFilteredProducts('color');
        const colors = [...new Set(colorProducts.map(p => (p.color||'').toUpperCase()))].sort();
        renderPills(containers.color, colors, state.color, 'color');

        const sizeProducts = getFilteredProducts('size');
        const sizes = [...new Set(sizeProducts.map(p => p.talla))].sort();
        renderPills(containers.size, sizes, state.size, 'size');
    }

    const btnReset = document.getElementById('btn-reset-advanced');
    if (btnReset) {
        btnReset.onclick = () => {
            state.cat = '';
            state.brand = '';
            state.ref = '';
            state.color = '';
            state.size = '';
            updateDropdownOptions();
        };
    }

    const btnSync = document.getElementById('btn-sync-catalog');
    if (btnSync) {
        console.log("Boton Sincronizar encontrado y evento click asignado.");
        btnSync.onclick = () => {
            console.log("Boton Sincronizar PRESIONADO!");
            syncProductsFromServer();
        };
    } else {
        console.error("Boton Sincronizar NO FUE ENCONTRADO en el DOM!");
    }

    updateDropdownOptions();
}


// ============================================================================
// MODULO: INVENTARIOS CÍCLICOS
// ============================================================================
let currentConteoId = null;

// Toggles de Ajustes
if (document.getElementById('btn-show-ajustes-hist')) {
    document.getElementById('btn-show-ajustes-hist').addEventListener('click', () => {
        document.getElementById('btn-show-ajustes-hist').classList.add('active');
        document.getElementById('btn-show-ajustes-ciclicos').classList.remove('active');
        document.getElementById('view-ajustes-hist').style.display = 'block';
        document.getElementById('view-ajustes-ciclicos').style.display = 'none';
    });

    document.getElementById('btn-show-ajustes-ciclicos').addEventListener('click', () => {
        document.getElementById('btn-show-ajustes-ciclicos').classList.add('active');
        document.getElementById('btn-show-ajustes-hist').classList.remove('active');
        document.getElementById('view-ajustes-ciclicos').style.display = 'block';
        document.getElementById('view-ajustes-hist').style.display = 'none';
        loadConteos();
    });
}

async function loadConteos() {
    try {
        const response = await apiFetch('/inventario/conteos');
        const data = await response.json();
        const tbody = document.getElementById('conteos-table-body');
        if(!tbody) return;
        tbody.innerHTML = '';
        data.forEach(c => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>CONT-${c.id}</td>
                <td>${new Date(c.fecha).toLocaleString()}</td>
                <td>${c.bodega_nombre}</td>
                <td>${c.username}</td>
                <td><span class="status-badge ${c.estado === 'PROCESADO' ? 'success' : 'warning'}">${c.estado}</span></td>
                <td>${c.fecha_procesado ? new Date(c.fecha_procesado).toLocaleString() : 'N/A'}</td>
                <td>
                    <button class="action-btn-primary" onclick="openConteoModal(${c.id})" style="padding: 5px 10px; font-size: 0.85em;">
                        ${c.estado === 'PROCESADO' ? '<i class="fa-solid fa-eye"></i> Ver' : '<i class="fa-solid fa-edit"></i> Continuar'}
                    </button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        console.error('Error loading conteos:', e);
    }
}

document.body.addEventListener('click', (e) => {
    // Toggle Password Visibility
    if (e.target.closest('#toggle-login-password')) {
        const toggleIcon = e.target.closest('#toggle-login-password');
        const passwordInput = document.getElementById('login-password');
        if (passwordInput.type === 'password') {
            passwordInput.type = 'text';
            toggleIcon.classList.remove('fa-eye');
            toggleIcon.classList.add('fa-eye-slash');
        } else {
            passwordInput.type = 'password';
            toggleIcon.classList.remove('fa-eye-slash');
            toggleIcon.classList.add('fa-eye');
        }
    }

    if (e.target.closest('#btn-add-conteo')) {
        currentConteoId = null;
        document.getElementById('conteo-observaciones').value = '';
        document.getElementById('conteo-observaciones').disabled = false;
        document.getElementById('btn-start-conteo').style.display = 'block';
        document.getElementById('conteo-hoja-trabajo').style.display = 'none';
        document.getElementById('conteo-footer-actions').style.display = 'none';
        document.getElementById('conteo-status-badge').style.display = 'none';
        document.getElementById('modal-conteo-ciclico-overlay').classList.add('active');
    }
    
    if (e.target.closest('#btn-close-conteo-modal')) {
        document.getElementById('modal-conteo-ciclico-overlay').classList.remove('active');
        if (currentConteoId) loadConteos();
    }
    
    // Modal Cambio de Clave Obligatorio
    if (e.target.closest('#btn-submit-cambio-clave')) {
        const actual = document.getElementById('cc-clave-actual').value;
        const nueva = document.getElementById('cc-nueva-clave').value;
        const confirm = document.getElementById('cc-confirmar-clave').value;
        
        if (!actual || !nueva || !confirm) {
            alert('Por favor, completa todos los campos.');
            return;
        }
        
        if (nueva !== confirm) {
            alert('Las contraseñas nuevas no coinciden.');
            return;
        }
        
        if (nueva.length < 8 || !/[A-Z]/.test(nueva) || !/[0-9]/.test(nueva)) {
            alert('La nueva contraseña no cumple con los requisitos de seguridad.');
            return;
        }
        
        const token = localStorage.getItem('gemaerp_token');
        fetch(`${API_URL}/auth/cambiar_clave`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({ clave_actual: actual, nueva_clave: nueva })
        })
        .then(res => res.json().then(data => ({ status: res.status, ok: res.ok, body: data })))
        .then(async response => {
            if (response.ok) {
                alert('¡Contraseña actualizada exitosamente!');
                document.getElementById('modal-cambio-clave-obligatorio').classList.remove('active');
                document.getElementById('form-login').reset();
                document.getElementById('cc-clave-actual').value = '';
                document.getElementById('cc-nueva-clave').value = '';
                document.getElementById('cc-confirmar-clave').value = '';
                
                const user = JSON.parse(localStorage.getItem('gemaerp_user'));
                applyRBAC(user.rol);
                await initApp();
            } else {
                alert(`Error: ${response.body.detail || 'No se pudo cambiar la contraseña'}`);
            }
        })
        .catch(err => {
            console.error(err);
            alert('Error de red al intentar cambiar la contraseña.');
        });
    }
});

if (document.getElementById('btn-start-conteo')) {
    document.getElementById('btn-start-conteo').addEventListener('click', async () => {
        const obs = document.getElementById('conteo-observaciones').value;
        try {
            const user = JSON.parse(localStorage.getItem('gemaerp_user') || '{}');
            const response = await apiFetch('/inventario/conteos', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    id_bodega: 1,
                    observaciones: obs,
                    id_usuario: user.id || 1
                })
            });
            if (response.ok) {
                const res = await response.json();
                alert('Conteo iniciado. Generando hoja de trabajo...');
                openConteoModal(res.id);
            } else {
                alert('Error al crear conteo');
            }
        } catch (e) {
            alert('Error de conexión');
        }
    });
}

window.openConteoModal = async (id) => {
    currentConteoId = id;
    try {
        const response = await apiFetch(`/inventario/conteos/${id}`);
        if (!response.ok) return;
        const data = await response.json();
        
        document.getElementById('conteo-observaciones').value = data.conteo.observaciones || '';
        document.getElementById('conteo-observaciones').disabled = true;
        
        const badge = document.getElementById('conteo-status-badge');
        badge.textContent = data.conteo.estado;
        badge.className = `status-badge ${data.conteo.estado === 'PROCESADO' ? 'success' : 'warning'}`;
        badge.style.display = 'inline-block';
        
        document.getElementById('btn-start-conteo').style.display = 'none';
        
        const tbody = document.getElementById('conteo-detalle-body');
        tbody.innerHTML = '';
        
        const isProcessed = data.conteo.estado === 'PROCESADO';
        
        data.detalles.forEach(d => {
            const tr = document.createElement('tr');
            
            // Calc diff colors
            let diffHtml = d.diferencia;
            if (isProcessed) {
                if (d.diferencia > 0) diffHtml = `<span style="color:var(--success-color)">+${d.diferencia} (Sobrante)</span>`;
                else if (d.diferencia < 0) diffHtml = `<span style="color:var(--danger-color)">${d.diferencia} (Faltante)</span>`;
                else diffHtml = `<span style="color:var(--text-muted)">0</span>`;
            }
            
            tr.innerHTML = `
                <td>${d.referencia}</td>
                <td>${d.nombre}</td>
                <td>${d.marca || '-'}</td>
                <td>${d.color || '-'}</td>
                <td>${d.talla || '-'}</td>
                <td>${d.stock_teorico}</td>
                <td>
                    <input type="number" class="modern-input conteo-input" style="width:80px; padding:4px;" 
                           data-id="${d.id_producto}" value="${d.stock_fisico}" ${isProcessed ? 'disabled' : ''}>
                </td>
                <td id="diff-${d.id_producto}">${isProcessed ? diffHtml : '-'}</td>
            `;
            tbody.appendChild(tr);
        });
        
        // Add live difference calculation if not processed
        if (!isProcessed) {
            document.querySelectorAll('.conteo-input').forEach(input => {
                input.addEventListener('input', (e) => {
                    const idProd = e.target.getAttribute('data-id');
                    const fis = parseFloat(e.target.value) || 0;
                    const dObj = data.detalles.find(x => x.id_producto == idProd);
                    const teorico = parseFloat(dObj.stock_teorico) || 0;
                    const diff = fis - teorico;
                    
                    const tdDiff = document.getElementById(`diff-${idProd}`);
                    if (diff > 0) tdDiff.innerHTML = `<span style="color:var(--success-color)">+${diff}</span>`;
                    else if (diff < 0) tdDiff.innerHTML = `<span style="color:var(--danger-color)">${diff}</span>`;
                    else tdDiff.innerHTML = `<span style="color:var(--text-muted)">0</span>`;
                });
                // Trigger once to show initial diffs if resumed
                input.dispatchEvent(new Event('input'));
            });
        }
        
        document.getElementById('conteo-hoja-trabajo').style.display = 'block';
        
        const footer = document.getElementById('conteo-footer-actions');
        if (isProcessed) {
            footer.style.display = 'none';
        } else {
            footer.style.display = 'flex';
        }
        
        document.getElementById('modal-conteo-ciclico-overlay').classList.add('active');
        
    } catch (e) {
        console.error(e);
    }
};

if (document.getElementById('btn-save-conteo')) {
    document.getElementById('btn-save-conteo').addEventListener('click', async () => {
        if (!currentConteoId) return;
        
        const detalles = [];
        document.querySelectorAll('.conteo-input').forEach(input => {
            detalles.push({
                id_producto: parseInt(input.getAttribute('data-id')),
                stock_fisico: parseFloat(input.value) || 0
            });
        });
        
        try {
            const response = await apiFetch(`/inventario/conteos/${currentConteoId}`, {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ detalles })
            });
            if (response.ok) {
                alert('Progreso guardado correctamente.');
            } else {
                alert('Error al guardar el progreso.');
            }
        } catch (e) {
            alert('Error de conexión.');
        }
    });
}

if (document.getElementById('btn-process-conteo')) {
    document.getElementById('btn-process-conteo').addEventListener('click', async () => {
        if (!currentConteoId) return;
        if (!confirm('¿Estás seguro de procesar el conteo? Esto generará ajustes de inventario automáticos y actualizará el stock real del sistema.')) return;
        
        // First save the current progress
        document.getElementById('btn-save-conteo').click();
        
        // Give it a tiny delay to ensure the save finishes before processing
        setTimeout(async () => {
            try {
                const response = await apiFetch(`/inventario/conteos/${currentConteoId}/procesar`, {
                    method: 'POST'
                });
                if (response.ok) {
                    alert('¡Conteo procesado con éxito! El stock ha sido actualizado.');
                    document.getElementById('modal-conteo-ciclico-overlay').classList.remove('active');
                    loadConteos();
                    loadAdjustments(); // Refresh historic adjustments
                    loadProducts(true); // Force sync products
                } else {
                    const err = await response.json();
                    alert(`Error: ${err.detail}`);
                }
            } catch (e) {
                alert('Error de conexión.');
            }
        }, 500);
    });
}



// =====================================================================
// LÓGICA DE MAESTROS DINÁMICOS
// =====================================================================
let currentMaestroType = 'bodegas';

document.getElementById('btn-show-maestros-bodegas')?.addEventListener('click', (e) => switchMaestroTab(e, 'bodegas'));
document.getElementById('btn-show-maestros-sucursales')?.addEventListener('click', (e) => switchMaestroTab(e, 'sucursales'));
document.getElementById('btn-show-maestros-unidades')?.addEventListener('click', (e) => switchMaestroTab(e, 'unidades'));
document.getElementById('btn-show-maestros-colores')?.addEventListener('click', (e) => switchMaestroTab(e, 'colores'));
document.getElementById('btn-show-maestros-tallas')?.addEventListener('click', (e) => switchMaestroTab(e, 'tallas'));

function switchMaestroTab(e, type) {
    document.querySelectorAll('.maestros-tabs .filter-btn').forEach(btn => btn.classList.remove('active'));
    e.target.classList.add('active');
    currentMaestroType = type;
    loadMaestros(type);
}

async function loadMaestros(type) {
    const tbody = document.getElementById('maestros-table-body');
    if(!tbody) return;
    tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;">Cargando...</td></tr>';
    
    try {
        const res = await apiFetch('/maestros/' + type);
        const data = await res.json();
        
        if (data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;">No hay registros</td></tr>';
            return;
        }
        
        tbody.innerHTML = data.map(item => {
            const isActivo = item.activo !== undefined ? item.activo : item.activa;
            const estadoBadge = isActivo 
                ? '<span class="status-badge status-entregada">ACTIVO</span>' 
                : '<span class="status-badge status-pendiente">INACTIVO</span>';
                
            let nombre = item.nombre || item.valor || item.abreviacion;
            let detalle = '';
            if (type === 'bodegas') detalle = item.ubicacion || '';
            if (type === 'sucursales') detalle = (item.direccion || '') + ' - ' + (item.telefono || '');
            if (type === 'unidades') detalle = item.nombre || '';
            
            return `
                <tr>
                    <td>${item.id}</td>
                    <td><strong>${nombre}</strong></td>
                    <td>${detalle}</td>
                    <td>${estadoBadge}</td>
                    <td>
                        <div style="display:flex; gap:5px;">
                            <button class="action-btn-secondary" onclick="toggleMaestro('${type}', ${item.id})" title="Cambiar Estado">
                                <i class="fa-solid fa-power-off"></i>
                            </button>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');
    } catch (e) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; color:red;">Error cargando datos</td></tr>';
    }
}

async function toggleMaestro(type, id) {
    if(!confirm('¿Cambiar el estado de este registro?')) return;
    try {
        const res = await apiFetch(`/maestros/${type}/${id}/toggle`, { method: 'PUT' });
        if(res.ok) {
            loadMaestros(type);
            await cacheMaestrosList(); // refresh cache
        } else {
            alert('Error al actualizar estado');
        }
    } catch(e) {
        alert('Error de red');
    }
}

document.getElementById('btn-add-maestro')?.addEventListener('click', () => {
    document.getElementById('maestro-type').value = currentMaestroType;
    document.getElementById('form-maestro').reset();
    
    document.getElementById('maestro-field-detalle').style.display = 'none';
    document.getElementById('maestro-field-detalle2').style.display = 'none';
    document.getElementById('maestro-field-detalle3').style.display = 'none';
    
    if (currentMaestroType === 'bodegas') {
        document.getElementById('maestro-field-detalle').style.display = 'block';
        document.querySelector('#maestro-field-detalle label').innerText = 'Ubicación:';
        document.querySelector('#maestro-field-nombre label').innerText = 'Nombre de Bodega:';
    } else if (currentMaestroType === 'sucursales') {
        document.getElementById('maestro-field-detalle').style.display = 'block';
        document.querySelector('#maestro-field-detalle label').innerText = 'Dirección:';
        document.getElementById('maestro-field-detalle2').style.display = 'block';
        document.getElementById('maestro-field-detalle3').style.display = 'block';
        document.querySelector('#maestro-field-nombre label').innerText = 'Nombre de Sucursal:';
    } else if (currentMaestroType === 'unidades') {
        document.getElementById('maestro-field-detalle').style.display = 'block';
        document.querySelector('#maestro-field-detalle label').innerText = 'Nombre completo:';
        document.querySelector('#maestro-field-nombre label').innerText = 'Abreviación (Ej: UND):';
    } else {
        document.querySelector('#maestro-field-nombre label').innerText = 'Valor (Ej: BLANCO, 42):';
    }
    
    document.getElementById('modal-maestro-overlay').classList.add('active');
});

document.getElementById('btn-close-maestro-modal')?.addEventListener('click', () => {
    document.getElementById('modal-maestro-overlay').classList.remove('active');
});

document.getElementById('form-maestro')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const type = document.getElementById('maestro-type').value;
    const nombre = document.getElementById('maestro-nombre').value.toUpperCase();
    const det1 = document.getElementById('maestro-detalle').value.toUpperCase();
    const det2 = document.getElementById('maestro-detalle2').value.toUpperCase();
    const det3 = document.getElementById('maestro-detalle3').value.toUpperCase();
    
    let payload = {};
    if (type === 'bodegas') {
        payload = { nombre: nombre, ubicacion: det1 };
    } else if (type === 'sucursales') {
        payload = { nombre: nombre, direccion: det1, telefono: det2, encargado: det3 };
    } else if (type === 'unidades') {
        payload = { abreviacion: nombre, nombre: det1 };
    } else if (type === 'colores' || type === 'tallas') {
        payload = { valor: nombre };
    }
    
    try {
        const res = await apiFetch('/maestros/' + type, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(payload)
        });
        if(res.ok) {
            document.getElementById('modal-maestro-overlay').classList.remove('active');
            loadMaestros(type);
            await cacheMaestrosList(); // Refresh global dropdowns
        } else {
            const err = await res.json();
            alert('Error: ' + err.detail);
        }
    } catch(err) {
        alert('Error de conexión');
    }
});

let cachedTallas = [
    { valor: "18", activo: 1 }, { valor: "19", activo: 1 }, { valor: "20", activo: 1 },
    { valor: "21", activo: 1 }, { valor: "22", activo: 1 }, { valor: "23", activo: 1 },
    { valor: "24", activo: 1 }, { valor: "25", activo: 1 }, { valor: "26", activo: 1 },
    { valor: "27", activo: 1 }, { valor: "28", activo: 1 }, { valor: "29", activo: 1 },
    { valor: "30", activo: 1 }, { valor: "31", activo: 1 }, { valor: "32", activo: 1 },
    { valor: "33", activo: 1 }, { valor: "34", activo: 1 }, { valor: "35", activo: 1 },
    { valor: "36", activo: 1 }, { valor: "37", activo: 1 }, { valor: "38", activo: 1 },
    { valor: "39", activo: 1 }, { valor: "40", activo: 1 }, { valor: "41", activo: 1 },
    { valor: "42", activo: 1 }, { valor: "43", activo: 1 }, { valor: "44", activo: 1 },
    { valor: "45", activo: 1 }, { valor: "UNICA", activo: 1 }
];
let cachedColores = [
    { valor: "BLANCO", activo: 1 }, { valor: "NEGRO", activo: 1 }, { valor: "AZUL", activo: 1 },
    { valor: "ROJO", activo: 1 }, { valor: "GRIS", activo: 1 }, { valor: "CAFE", activo: 1 },
    { valor: "BEIGE", activo: 1 }, { valor: "AMARILLO", activo: 1 }, { valor: "VERDE", activo: 1 },
    { valor: "ROSA", activo: 1 }, { valor: "MORADO", activo: 1 }, { valor: "NARANJA", activo: 1 },
    { valor: "MULTICOLOR", activo: 1 }, { valor: "SURTIDO", activo: 1 }
];
let cachedUnidades = [];

async function cacheMaestrosList() {
    try {
        const [resTallas, resColores, resUnidades] = await Promise.all([
            apiFetch('/maestros/tallas'),
            apiFetch('/maestros/colores'),
            apiFetch('/maestros/unidades')
        ]);
        
        if (resTallas.ok) cachedTallas = await resTallas.json();
        if (resColores.ok) cachedColores = await resColores.json();
        if (resUnidades.ok) cachedUnidades = await resUnidades.json();
        
        populateDropdowns();
    } catch (e) {
        console.error("Error cacheando maestros", e);
    }
}

function populateDropdowns() {
    // Fill shoe color dropdowns
    const colorSelects = document.querySelectorAll('#shoe-color, #edit-shoe-color');
    colorSelects.forEach(sel => {
        const currentVal = sel.value; // preserve selection
        sel.innerHTML = '<option value="">Seleccione un color</option>';
        cachedColores.filter(c => c.activo).forEach(c => {
            sel.innerHTML += `<option value="${c.valor}">${c.valor}</option>`;
        });
        sel.innerHTML += '<option value="GENERAL">OTRA / GENERAL</option>';
        if (currentVal) sel.value = currentVal;
    });
    
    // Fill shoe size dropdowns
    const sizeSelects = document.querySelectorAll('#shoe-size, #edit-shoe-size');
    sizeSelects.forEach(sel => {
        const currentVal = sel.value;
        sel.innerHTML = '<option value="">Seleccione una talla</option>';
        cachedTallas.filter(t => t.activo).forEach(t => {
            sel.innerHTML += `<option value="${t.valor}">${t.valor}</option>`;
        });
        sel.innerHTML += '<option value="UNICA">ÚNICA</option>';
        if (currentVal) sel.value = currentVal;
    });

    // Dynamic checkboxes for Registrar Zapato colors
    const colorsContainer = document.getElementById('shoe-colors-container');
    if (colorsContainer) {
        const checkedColors = Array.from(colorsContainer.querySelectorAll('input[name="shoe-color"]:checked')).map(cb => cb.value);
        colorsContainer.innerHTML = '';
        cachedColores.filter(c => c.activo).forEach(c => {
            const isChecked = checkedColors.includes(c.valor) ? 'checked' : '';
            colorsContainer.innerHTML += `
                <label style="display: flex; align-items: center; gap: 6px; font-size: 11px; cursor: pointer;">
                    <input type="checkbox" name="shoe-color" value="${c.valor}" ${isChecked}> ${c.valor}
                </label>
            `;
        });
    }

    // Dynamic checkboxes for Registrar Zapato sizes
    const sizesContainer = document.getElementById('shoe-sizes-container');
    if (sizesContainer) {
        const checkedSizes = Array.from(sizesContainer.querySelectorAll('input[name="shoe-size"]:checked')).map(cb => cb.value);
        sizesContainer.innerHTML = '';
        cachedTallas.filter(t => t.activo).forEach(t => {
            const isChecked = checkedSizes.includes(t.valor) ? 'checked' : '';
            sizesContainer.innerHTML += `
                <label style="display: flex; align-items: center; gap: 4px; font-size: 11px; cursor: pointer;">
                    <input type="checkbox" name="shoe-size" value="${t.valor}" ${isChecked}> ${t.valor}
                </label>
            `;
        });
    }
}


// =====================================================================
// MODULO: CONFIGURACIÓN DE EMPRESA
// =====================================================================
async function loadConfiguracionTab() {
    try {
        const response = await apiFetch('/configuracion');
        if (response.ok) {
            const data = await response.json();
            document.getElementById('config-razon-social').value = data.razon_social || '';
            document.getElementById('config-nombre-comercial').value = data.nombre_comercial || '';
            document.getElementById('config-nit').value = data.nit || '';
            document.getElementById('config-iva').value = data.iva_defecto || 19.00;
            document.getElementById('config-uvt').value = data.uvt_vigente || 50000.00;
            document.getElementById('config-impuesto-bolsa').value = data.impuesto_bolsa || 100.00;
            document.getElementById('config-ciudad').value = data.ciudad || 'BOGOTA';
            document.getElementById('config-direccion').value = data.direccion || '';
            document.getElementById('config-telefono').value = data.telefono || '';
            document.getElementById('config-descontar-insumos').checked = data.descontar_insumos_automatica === 1;
        }
    } catch (e) {
        console.error("Error al cargar configuración", e);
    }
}

document.getElementById('form-configuracion')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
        nit: document.getElementById('config-nit').value,
        razon_social: document.getElementById('config-razon-social').value,
        nombre_comercial: document.getElementById('config-nombre-comercial').value || null,
        iva_defecto: parseFloat(document.getElementById('config-iva').value),
        uvt_vigente: parseFloat(document.getElementById('config-uvt').value),
        impuesto_bolsa: parseFloat(document.getElementById('config-impuesto-bolsa').value),
        ciudad: document.getElementById('config-ciudad').value,
        direccion: document.getElementById('config-direccion').value || null,
        telefono: document.getElementById('config-telefono').value || null,
        descontar_insumos_automatica: document.getElementById('config-descontar-insumos').checked ? 1 : 0
    };
    try {
        const response = await apiFetch('/configuracion', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (response.ok) {
            alert('Configuración de empresa actualizada correctamente.');
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        alert('Error de red al guardar la configuración.');
    }
});


// =====================================================================
// MODULO: NÓMINA & EMPLEADOS
// =====================================================================
let currentNominaView = 'periodos'; // 'periodos' o 'empleados'
let loadedNominaId = null;

// Tab toggles
document.getElementById('btn-show-nomina-periodos')?.addEventListener('click', () => {
    switchNominaView('periodos');
});
document.getElementById('btn-show-nomina-empleados')?.addEventListener('click', () => {
    switchNominaView('empleados');
});

function switchNominaView(view) {
    currentNominaView = view;
    document.getElementById('btn-show-nomina-periodos').classList.toggle('active', view === 'periodos');
    document.getElementById('btn-show-nomina-empleados').classList.toggle('active', view === 'empleados');
    document.getElementById('view-nomina-periodos').style.display = view === 'periodos' ? 'block' : 'none';
    document.getElementById('view-nomina-empleados').style.display = view === 'empleados' ? 'block' : 'none';
    if (view === 'periodos') loadNominaPeriodos();
    if (view === 'empleados') loadNominaEmpleados();
}

async function loadNominaTab() {
    switchNominaView('periodos');
}

// 1. Empleados
async function loadNominaEmpleados() {
    const tbody = document.getElementById('nomina-empleados-table-body');
    if (!tbody) return;
    tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;">Cargando empleados...</td></tr>';
    try {
        const res = await apiFetch('/empleados');
        if (res.ok) {
            const data = await res.json();
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;">No hay empleados registrados</td></tr>';
                return;
            }
            tbody.innerHTML = data.map(emp => `
                <tr>
                    <td><strong>${emp.tipo_documento} ${emp.documento}</strong></td>
                    <td>${emp.nombre_completo}</td>
                    <td>$ ${emp.salario_base.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                    <td>${emp.tipo_contrato}</td>
                    <td>${emp.riesgo_arl}</td>
                    <td>${emp.banco_nombre || '-'} (${emp.banco_tipo_cuenta} Cta: ${emp.banco_numero_cuenta || '-'})</td>
                    <td><span class="badge ${emp.activo ? 'badge-active' : 'badge-inactive'}">${emp.activo ? 'ACTIVO' : 'INACTIVO'}</span></td>
                    <td>
                        <button class="action-btn-primary" onclick="editarEmpleado(${emp.id}, '${emp.tipo_documento}', '${emp.documento}', '${emp.nombre_completo}', '${emp.telefono}', '${emp.email}', '${emp.direccion}', '${emp.banco_nombre}', '${emp.banco_tipo_cuenta}', '${emp.banco_numero_cuenta}', ${emp.salario_base}, '${emp.tipo_contrato}', '${emp.fecha_ingreso}', ${emp.activo ? 1 : 0}, '${emp.riesgo_arl}')" title="Editar" style="padding: 4px 8px; font-size:12px; margin:0;">
                            <i class="fa-solid fa-pen"></i>
                        </button>
                    </td>
                </tr>
            `).join('');
        }
    } catch (e) {
        tbody.innerHTML = '<tr><td colspan="8" style="text-align:center; color: var(--primary);">Error de red al cargar empleados</td></tr>';
    }
}

// Modal Empleado
const modalEmpleado = document.getElementById('modal-add-empleado-overlay');
document.getElementById('btn-add-empleado')?.addEventListener('click', () => {
    document.getElementById('form-add-empleado').reset();
    document.getElementById('empleado-id').value = '';
    document.getElementById('modal-empleado-title').textContent = 'Registrar Nuevo Empleado';
    modalEmpleado.classList.add('active');
});

const closeEmpleadoModal = () => {
    modalEmpleado.classList.remove('active');
};
document.getElementById('btn-close-empleado-modal')?.addEventListener('click', closeEmpleadoModal);
document.getElementById('btn-cancel-empleado')?.addEventListener('click', closeEmpleadoModal);

window.editarEmpleado = (id, tipo_doc, doc, nombre, tel, email, dir, banco, tipo_cta, cta, salario, contrato, fecha, activo, arl) => {
    document.getElementById('empleado-id').value = id;
    document.getElementById('empleado-tipo-doc').value = tipo_doc;
    document.getElementById('empleado-documento').value = doc;
    document.getElementById('empleado-nombre').value = nombre;
    document.getElementById('empleado-telefono').value = tel === 'null' ? '' : tel;
    document.getElementById('empleado-email').value = email === 'null' ? '' : email;
    document.getElementById('empleado-direccion').value = dir === 'null' ? '' : dir;
    document.getElementById('empleado-banco-nombre').value = banco === 'null' ? '' : banco;
    document.getElementById('empleado-banco-tipo').value = tipo_cta;
    document.getElementById('empleado-banco-numero').value = cta === 'null' ? '' : cta;
    document.getElementById('empleado-salario').value = salario;
    document.getElementById('empleado-contrato').value = contrato;
    document.getElementById('empleado-arl').value = arl;
    document.getElementById('empleado-fecha-ingreso').value = fecha;
    document.getElementById('empleado-activo').value = activo;
    document.getElementById('modal-empleado-title').textContent = 'Editar Empleado';
    modalEmpleado.classList.add('active');
};

document.getElementById('form-add-empleado')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('empleado-id').value;
    const payload = {
        tipo_documento: document.getElementById('empleado-tipo-doc').value,
        documento: document.getElementById('empleado-documento').value,
        nombre_completo: document.getElementById('empleado-nombre').value,
        telefono: document.getElementById('empleado-telefono').value || "",
        email: document.getElementById('empleado-email').value || "",
        direccion: document.getElementById('empleado-direccion').value || "",
        banco_nombre: document.getElementById('empleado-banco-nombre').value || "",
        banco_tipo_cuenta: document.getElementById('empleado-banco-tipo').value,
        banco_numero_cuenta: document.getElementById('empleado-banco-numero').value || "",
        salario_base: parseFloat(document.getElementById('empleado-salario').value),
        tipo_contrato: document.getElementById('empleado-contrato').value,
        fecha_ingreso: document.getElementById('empleado-fecha-ingreso').value,
        riesgo_arl: document.getElementById('empleado-arl').value,
        activo: parseInt(document.getElementById('empleado-activo').value)
    };
    try {
        let url = '/empleados';
        let method = 'POST';
        if (id) {
            url = `/empleados/${id}`;
            method = 'PUT';
        }
        const res = await apiFetch(url, {
            method: method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (res.ok) {
            alert(id ? 'Empleado actualizado.' : 'Empleado registrado.');
            closeEmpleadoModal();
            loadNominaEmpleados();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (err) {
        alert('Error de red al guardar empleado.');
    }
});

// 2. Períodos de Nómina
async function loadNominaPeriodos() {
    const tbody = document.getElementById('nomina-periodos-table-body');
    if (!tbody) return;
    tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;">Cargando períodos...</td></tr>';
    try {
        const res = await apiFetch('/nominas');
        if (res.ok) {
            const data = await res.json();
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;">No hay nóminas generadas</td></tr>';
                return;
            }
            const mesesStr = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"];
            tbody.innerHTML = data.map(nom => `
                <tr>
                    <td><strong>${mesesStr[nom.mes]} / ${nom.anio}</strong></td>
                    <td>${nom.fecha_liquidacion}</td>
                    <td>$ ${nom.total_devengados.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                    <td>$ ${nom.total_deducciones.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                    <td>$ ${nom.total_neto.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                    <td><span class="status-badge ${nom.estado === 'LIQUIDADA' ? 'success' : 'warning'}">${nom.estado}</span></td>
                    <td>
                        <button class="action-btn-primary" onclick="verDetalleNomina(${nom.id})" style="padding: 4px 8px; font-size:12px; margin:0;">
                            <i class="fa-solid fa-eye"></i> Ver Liquidación
                        </button>
                    </td>
                </tr>
            `).join('');
        }
    } catch (e) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color: var(--primary);">Error de red al cargar períodos</td></tr>';
    }
}

// Generar Período
document.getElementById('btn-generate-nomina')?.addEventListener('click', async () => {
    const mes = parseInt(document.getElementById('nomina-mes').value);
    const anio = parseInt(document.getElementById('nomina-anio').value);
    try {
        const res = await apiFetch('/nominas', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mes, anio })
        });
        if (res.ok) {
            alert('Período de nómina generado exitosamente.');
            loadNominaPeriodos();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error de red al generar el período.');
    }
});

// Ver Detalle Liquidación Período
const modalViewNomina = document.getElementById('modal-view-nomina-overlay');
document.getElementById('btn-close-view-nomina-modal')?.addEventListener('click', () => {
    modalViewNomina.classList.remove('active');
});

window.verDetalleNomina = async (id) => {
    loadedNominaId = id;
    const label = document.getElementById('view-nomina-periodo-label');
    const tbody = document.getElementById('nomina-detalles-table-body');
    const btnLiquidar = document.getElementById('btn-liquidar-nomina-confirm');
    
    tbody.innerHTML = '<tr><td colspan="12" style="text-align:center;">Cargando liquidaciones...</td></tr>';
    modalViewNomina.classList.add('active');

    try {
        const res = await apiFetch(`/nominas/${id}`);
        if (res.ok) {
            const data = await res.json();
            const cab = data.cabecera;
            const det = data.detalles;
            
            const mesesStr = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"];
            label.textContent = `${mesesStr[cab.mes]} / ${cab.anio}`;
            
            document.getElementById('lbl-nomina-tot-dev').textContent = `$ ${cab.total_devengados.toLocaleString(undefined, {minimumFractionDigits:2})}`;
            document.getElementById('lbl-nomina-tot-ded').textContent = `$ ${cab.total_deducciones.toLocaleString(undefined, {minimumFractionDigits:2})}`;
            document.getElementById('lbl-nomina-tot-neto').textContent = `$ ${cab.total_neto.toLocaleString(undefined, {minimumFractionDigits:2})}`;
            
            const statusBadge = document.getElementById('lbl-nomina-estado');
            statusBadge.textContent = cab.estado;
            statusBadge.className = `status-badge ${cab.estado === 'LIQUIDADA' ? 'success' : 'warning'}`;

            if (cab.estado === 'BORRADOR') {
                btnLiquidar.style.display = 'block';
            } else {
                btnLiquidar.style.display = 'none';
            }

            tbody.innerHTML = det.map(d => {
                const extrasYOtros = d.horas_extras_recargos + d.otros_devengados;
                const fspYOtros = d.deduccion_fsp + d.otras_deducciones;
                
                const editBtn = cab.estado === 'BORRADOR' ? `
                    <button class="action-btn-primary" onclick="editarLineaNomina(${d.id}, '${d.nombre_completo}', ${d.dias_trabajados}, ${d.horas_extras_recargos}, ${d.otros_devengados}, ${d.otras_deducciones})" style="padding: 4px 6px; font-size:11px; margin:0;" title="Ajustar Conceptos">
                        <i class="fa-solid fa-edit"></i>
                    </button>
                ` : '-';
                
                return `
                    <tr>
                        <td><strong>${d.nombre_completo}</strong><br><small>${d.documento}</small></td>
                        <td>${d.dias_trabajados} días</td>
                        <td>$ ${d.salario_devengado.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                        <td>$ ${d.auxilio_transporte.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                        <td>$ ${extrasYOtros.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                        <td><strong>$ ${d.total_devengado.toLocaleString(undefined, {minimumFractionDigits:2})}</strong></td>
                        <td>$ ${d.deduccion_salud.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                        <td>$ ${d.deduccion_pension.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                        <td>$ ${fspYOtros.toLocaleString(undefined, {minimumFractionDigits:2})}</td>
                        <td><strong>$ ${d.total_deducido.toLocaleString(undefined, {minimumFractionDigits:2})}</strong></td>
                        <td><strong style="color: #10b981;">$ ${d.neto_pagar.toLocaleString(undefined, {minimumFractionDigits:2})}</strong></td>
                        <td>${editBtn}</td>
                    </tr>
                `;
            }).join('');
        }
    } catch (e) {
        tbody.innerHTML = '<tr><td colspan="12" style="text-align:center; color: var(--primary);">Error al cargar detalle de liquidaciones</td></tr>';
    }
};

// Editar Línea
const modalEditLinea = document.getElementById('modal-edit-nomina-linea-overlay');
document.getElementById('btn-close-edit-linea-modal')?.addEventListener('click', () => {
    modalEditLinea.classList.remove('active');
});
document.getElementById('btn-cancel-edit-linea')?.addEventListener('click', () => {
    modalEditLinea.classList.remove('active');
});

window.editarLineaNomina = (id, nombre, dias, extras, otros, deducciones) => {
    document.getElementById('edit-linea-id').value = id;
    document.getElementById('edit-linea-nombre').value = nombre;
    document.getElementById('edit-linea-dias').value = dias;
    document.getElementById('edit-linea-extras').value = extras;
    document.getElementById('edit-linea-otros-dev').value = otros;
    document.getElementById('edit-linea-otras-ded').value = deducciones;
    modalEditLinea.classList.add('active');
};

document.getElementById('form-edit-nomina-linea')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('edit-linea-id').value;
    const payload = {
        dias_trabajados: parseInt(document.getElementById('edit-linea-dias').value),
        horas_extras: parseFloat(document.getElementById('edit-linea-extras').value),
        otros_devengados: parseFloat(document.getElementById('edit-linea-otros-dev').value),
        otras_deducciones: parseFloat(document.getElementById('edit-linea-otras-ded').value)
    };
    try {
        const res = await apiFetch(`/nominas/detalle/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (res.ok) {
            alert('Valores actualizados.');
            modalEditLinea.classList.remove('active');
            verDetalleNomina(loadedNominaId);
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error de red al actualizar los valores.');
    }
});

// Cerrar y Contabilizar
document.getElementById('btn-liquidar-nomina-confirm')?.addEventListener('click', async () => {
    if (!loadedNominaId) return;
    if (!confirm('¿Estás seguro de liquidar y contabilizar permanentemente este período de nómina? Se generará el asiento contable balanceado diario de causación y provisiones PUC.')) return;
    try {
        const res = await apiFetch(`/nominas/${loadedNominaId}/liquidar`, { method: 'POST' });
        if (res.ok) {
            alert('Período de nómina liquidado, cerrado y contabilizado correctamente.');
            verDetalleNomina(loadedNominaId);
            loadNominaPeriodos();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error de red al liquidar la nómina.');
    }
});

// Habeas Data Anonymize customer handler
document.getElementById('btn-anonymize-customer')?.addEventListener('click', async () => {
    const id = document.getElementById('customer-id').value;
    if (!id) return;
    if (!confirm('¿Estás seguro de que deseas anonimizar de forma irreversible los datos de este cliente conforme a la Ley 1581 (Habeas Data)? Esta acción desactivará la cuenta y no se puede deshacer.')) return;
    try {
        const response = await apiFetch(`/clientes/${id}/anonimizar`, { method: 'POST' });
        if (response.ok) {
            alert('Cliente anonimizado legalmente.');
            document.getElementById('modal-add-customer-overlay').classList.remove('active');
            document.getElementById('form-add-customer').reset();
            loadCustomers();
        } else {
            const err = await response.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error de conexión.');
    }
});


// =====================================================================
// MÓDULO DE RECETAS & PRODUCCIÓN (TRANSFORMACIÓN ALIMENTOS)
// =====================================================================

// Cargar Tab de Recetas y Cocina
async function loadRecetasTab() {
    initRecetasEvents();
    await loadRecipesList();
    await loadProductionOrdersList();
    await populateRecipeProductSelects();
}

let recetasEventsInitialized = false;

function initRecetasEvents() {
    if (recetasEventsInitialized) return;
    
    // Sub-pestañas toggle
    const btnSubtabRecetas = document.getElementById('btn-subtab-recetas');
    const btnSubtabOrdenes = document.getElementById('btn-subtab-ordenes');
    const viewRecetas = document.getElementById('subtab-view-recetas');
    const viewOrdenes = document.getElementById('subtab-view-ordenes');

    btnSubtabRecetas?.addEventListener('click', () => {
        btnSubtabRecetas.classList.add('active');
        btnSubtabOrdenes.classList.remove('active');
        viewRecetas.style.display = 'block';
        viewOrdenes.style.display = 'none';
        loadRecipesList();
    });

    btnSubtabOrdenes?.addEventListener('click', () => {
        btnSubtabOrdenes.classList.add('active');
        btnSubtabRecetas.classList.remove('active');
        viewOrdenes.style.display = 'block';
        viewRecetas.style.display = 'none';
        loadProductionOrdersList();
    });

    // Panel crear receta toggle
    const btnNewRecipe = document.getElementById('btn-new-recipe');
    const panelCreateRecipe = document.getElementById('panel-create-recipe');
    const btnCancelCreateRecipe = document.getElementById('btn-cancel-create-recipe');

    btnNewRecipe?.addEventListener('click', () => {
        editingRecipeId = null;
        const title = panelCreateRecipe.querySelector('h3');
        if (title) title.innerText = "Nueva Receta / Fórmula de Consumo";
        panelCreateRecipe.style.display = 'block';
        btnNewRecipe.style.display = 'none';
        resetRecipeForm();
    });

    btnCancelCreateRecipe?.addEventListener('click', () => {
        editingRecipeId = null;
        panelCreateRecipe.style.display = 'none';
        btnNewRecipe.style.display = 'block';
    });

    // Añadir ingrediente dinámico
    document.getElementById('btn-recipe-add-ingredient-row')?.addEventListener('click', () => {
        addRecipeIngredientRow();
    });

    // Submit guardar receta
    document.getElementById('form-create-recipe')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveRecipe();
    });

    // Panel crear orden toggle
    const btnNewProdOrder = document.getElementById('btn-new-prod-order');
    const panelCreateProdOrder = document.getElementById('panel-create-prod-order');
    const btnCancelCreateProdOrder = document.getElementById('btn-cancel-create-prod-order');

    btnNewProdOrder?.addEventListener('click', () => {
        panelCreateProdOrder.style.display = 'block';
        btnNewProdOrder.style.display = 'none';
    });

    btnCancelCreateProdOrder?.addEventListener('click', () => {
        panelCreateProdOrder.style.display = 'none';
        btnNewProdOrder.style.display = 'block';
    });

    // Submit iniciar orden
    document.getElementById('form-create-prod-order')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        await saveProductionOrder();
    });

    recetasEventsInitialized = true;
}

function resetRecipeForm() {
    document.getElementById('form-create-recipe').reset();
    document.getElementById('recipe-ingredients-rows').innerHTML = '';
    // Añadir una primera fila de ingrediente por defecto
    addRecipeIngredientRow();
}

// Poblador de selectores con productos terminados e insumos
let allFoodProducts = [];

async function populateRecipeProductSelects() {
    try {
        const res = await apiFetch('/productos');
        if (res.ok) {
            allFoodProducts = await res.json();
            
            const selectFinished = document.getElementById('recipe-finished-product');
            const selectProdOrder = document.getElementById('prod-order-product');
            
            if (selectFinished && selectProdOrder) {
                selectFinished.innerHTML = '<option value="">-- Selecciona Producto --</option>';
                selectProdOrder.innerHTML = '<option value="">-- Selecciona Producto --</option>';
                
                allFoodProducts.forEach(p => {
                    if (p.tipo_item === 'PRODUCTO_TERMINADO' || p.tipo_item === 'SEMI_ELABORADO' || p.tipo_item === 'PRODUCTO') {
                        const opt = `<option value="${p.id}">${p.nombre} (${p.sku})</option>`;
                        selectFinished.insertAdjacentHTML('beforeend', opt);
                        selectProdOrder.insertAdjacentHTML('beforeend', opt);
                    }
                });
            }
        }
    } catch (e) {
        console.error('Error cargando listas de productos para recetas:', e);
    }
}

function addRecipeIngredientRow() {
    const container = document.getElementById('recipe-ingredients-rows');
    const index = container.children.length;
    
    // Crear opciones
    let options = '<option value="">-- Seleccionar Materia Prima --</option>';
    allFoodProducts.forEach(p => {
        if (p.tipo_item === 'MATERIA_PRIMA' || p.tipo_item === 'SEMI_ELABORADO' || p.tipo_item === 'PRODUCTO') {
            options += `<option value="${p.id}">${p.nombre} (${p.sku})</option>`;
        }
    });

    const rowHTML = `
        <div class="ingredient-row" style="display: flex; gap: 10px; align-items: center;" id="ing-row-${index}">
            <select class="modern-input ingredient-select" style="flex: 2;" required>
                ${options}
            </select>
            <input type="number" step="0.0001" class="modern-input ingredient-qty" placeholder="Cant. Requerida" style="flex: 1;" required>
            <input type="number" step="0.01" class="modern-input ingredient-merma" placeholder="% Merma" style="flex: 1;" value="0.00">
            <button type="button" class="action-btn-danger btn-remove-ing-row" style="padding: 10px 14px;" onclick="document.getElementById('ing-row-${index}').remove()">
                <i class="fa-solid fa-xmark"></i>
            </button>
        </div>
    `;
    container.insertAdjacentHTML('beforeend', rowHTML);
}

// Guardar receta en el backend
async function saveRecipe() {
    const id_prod = parseInt(document.getElementById('recipe-finished-product').value);
    const nombre = document.getElementById('recipe-name').value;
    const instrucciones = document.getElementById('recipe-instructions').value;
    
    const rows = document.querySelectorAll('.ingredient-row');
    const detalles = [];
    
    rows.forEach(r => {
        const id_insumo = parseInt(r.querySelector('.ingredient-select').value);
        const qty = parseFloat(r.querySelector('.ingredient-qty').value);
        const merma = parseFloat(r.querySelector('.ingredient-merma').value) || 0.00;
        if (id_insumo && qty > 0) {
            detalles.push({
                "id_insumo": id_insumo,
                "cantidad_teorica": qty,
                "porcentaje_merma_insumo": merma
            });
        }
    });

    if (detalles.length === 0) {
        alert('Debes agregar al menos un ingrediente válido.');
        return;
    }

    const payload = {
        "id_producto_terminado": id_prod,
        "nombre": nombre,
        "instrucciones": instrucciones,
        "detalles": detalles
    };

    const url = editingRecipeId ? `/formulas/${editingRecipeId}` : '/formulas';
    const method = editingRecipeId ? 'PUT' : 'POST';

    try {
        const res = await apiFetch(url, {
            method: method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (res.ok) {
            alert(editingRecipeId ? 'Receta actualizada exitosamente.' : 'Receta guardada exitosamente.');
            document.getElementById('panel-create-recipe').style.display = 'none';
            document.getElementById('btn-new-recipe').style.display = 'block';
            editingRecipeId = null;
            await loadRecipesList();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error al guardar la receta.');
    }
}

// Guardar orden de producción
async function saveProductionOrder() {
    const id_prod = parseInt(document.getElementById('prod-order-product').value);
    const qty = parseFloat(document.getElementById('prod-order-quantity').value);
    const labor = parseFloat(document.getElementById('prod-order-labor-cost').value) || 0.00;
    const notes = document.getElementById('prod-order-notes').value;

    const payload = {
        "id_producto": id_prod,
        "cantidad_a_producir": qty,
        "costo_mano_obra": labor,
        "observaciones": notes
    };

    try {
        const res = await apiFetch('/produccion/ordenes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (res.ok) {
            alert('Orden de producción iniciada correctamente (Borrador).');
            document.getElementById('panel-create-prod-order').style.display = 'none';
            document.getElementById('btn-new-prod-order').style.display = 'block';
            await loadProductionOrdersList();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error al crear orden de producción.');
    }
}

// Cargar recetas en la tabla
async function loadRecipesList() {
    try {
        const res = await apiFetch('/formulas');
        if (res.ok) {
            const list = await res.json();
            const tbody = document.getElementById('recipes-table-body');
            tbody.innerHTML = '';
            
            if (list.length === 0) {
                tbody.innerHTML = '<tr><td colspan="5" style="text-align: center;">No hay recetas registradas.</td></tr>';
                return;
            }

            list.forEach(r => {
                const tr = `
                    <tr>
                        <td>${r.id}</td>
                        <td><strong>${r.producto_nombre}</strong><br><small style="color: var(--text-muted);">${r.sku}</small></td>
                        <td>${r.nombre}</td>
                        <td>${r.instrucciones || '-'}</td>
                        <td style="text-align: center;">
                            <button class="action-btn-primary" style="padding: 4px 8px; font-size: 11px; margin-right: 6px; background-color: var(--primary);" onclick="editRecipe(${r.id})">
                                <i class="fa-solid fa-pen-to-square"></i> Modificar
                            </button>
                            <button class="action-btn-danger" style="padding: 4px 8px; font-size: 11px;" onclick="deleteRecipe(${r.id})">
                                <i class="fa-solid fa-trash-can"></i> Eliminar
                            </button>
                        </td>
                    </tr>
                `;
                tbody.insertAdjacentHTML('beforeend', tr);
            });
        }
    } catch (e) {
        console.error('Error al cargar recetas:', e);
    }
}

// Cargar ordenes de producción en la tabla
async function loadProductionOrdersList() {
    try {
        const res = await apiFetch('/produccion/ordenes');
        if (res.ok) {
            const list = await res.json();
            const tbody = document.getElementById('prod-orders-table-body');
            tbody.innerHTML = '';
            
            if (list.length === 0) {
                tbody.innerHTML = '<tr><td colspan="9" style="text-align: center;">No hay órdenes de producción iniciadas.</td></tr>';
                return;
            }

            list.forEach(o => {
                let actionBtn = '';
                let badgeClass = 'badge-secondary';
                
                if (o.estado === 'ELABORACION') {
                    badgeClass = 'badge-warning';
                    actionBtn = `
                        <button class="action-btn-primary" style="padding: 4px 8px; font-size: 11px; margin-right: 5px;" onclick="procesarOrdenProduccion(${o.id})">
                            <i class="fa-solid fa-fire-burner"></i> Completar
                        </button>
                        <button class="action-btn-danger" style="padding: 4px 8px; font-size: 11px;" onclick="anularOrdenProduccion(${o.id})">
                            <i class="fa-solid fa-ban"></i> Anular
                        </button>
                    `;
                } else if (o.estado === 'COMPLETADA') {
                    badgeClass = 'badge-success';
                    actionBtn = `
                        <button class="action-btn-danger" style="padding: 4px 8px; font-size: 11px;" onclick="anularOrdenProduccion(${o.id})">
                            <i class="fa-solid fa-ban"></i> Anular
                        </button>
                    `;
                } else if (o.estado === 'ANULADA') {
                    badgeClass = 'badge-danger';
                    actionBtn = `<span style="color: var(--text-muted); font-size: 11px;">Ninguna</span>`;
                }

                const tr = `
                    <tr>
                        <td>${o.id}</td>
                        <td><strong>${o.producto_nombre}</strong><br><small style="color: var(--text-muted);">${o.sku}</small></td>
                        <td style="text-align: right; font-weight: bold;">${o.cantidad_a_producir}</td>
                        <td style="text-align: right;">$ ${o.costo_total_insumos.toLocaleString('es-CO', { minimumFractionDigits: 2 })}</td>
                        <td style="text-align: right;">$ ${o.costo_mano_obra.toLocaleString('es-CO', { minimumFractionDigits: 2 })}</td>
                        <td style="text-align: right; font-weight: bold; color: var(--primary);">$ ${o.costo_total.toLocaleString('es-CO', { minimumFractionDigits: 2 })}</td>
                        <td style="text-align: center;"><span class="badge ${badgeClass}">${o.estado}</span></td>
                        <td>${o.fecha_creacion.split('.')[0]}</td>
                        <td style="text-align: center; display: flex; justify-content: center; align-items: center;">${actionBtn}</td>
                    </tr>
                `;
                tbody.insertAdjacentHTML('beforeend', tr);
            });
        }
    } catch (e) {
        console.error('Error al cargar órdenes de producción:', e);
    }
}

async function editRecipe(id) {
    try {
        const res = await apiFetch(`/formulas/${id}`);
        if (!res.ok) {
            alert('No se pudo cargar la receta del servidor.');
            return;
        }
        const recipe = await res.json();
        
        editingRecipeId = id;
        
        // Mostrar panel, ocultar botón de nueva receta
        const panelCreateRecipe = document.getElementById('panel-create-recipe');
        const btnNewRecipe = document.getElementById('btn-new-recipe');
        if (panelCreateRecipe) panelCreateRecipe.style.display = 'block';
        if (btnNewRecipe) btnNewRecipe.style.display = 'none';
        
        // Cambiar título del panel
        const title = panelCreateRecipe?.querySelector('h3');
        if (title) title.innerText = `Modificar Receta (ID: ${id})`;
        
        // Cargar campos básicos
        document.getElementById('recipe-finished-product').value = recipe.id_producto_terminado;
        document.getElementById('recipe-name').value = recipe.nombre;
        document.getElementById('recipe-instructions').value = recipe.instrucciones || '';
        
        // Limpiar ingredientes y cargar los existentes
        const container = document.getElementById('recipe-ingredients-rows');
        container.innerHTML = '';
        
        if (recipe.detalles && recipe.detalles.length > 0) {
            recipe.detalles.forEach((det, idx) => {
                // Generar las opciones del select
                let options = '<option value="">-- Seleccionar Materia Prima --</option>';
                allFoodProducts.forEach(p => {
                    if (p.tipo_item === 'MATERIA_PRIMA' || p.tipo_item === 'SEMI_ELABORADO' || p.tipo_item === 'PRODUCTO') {
                        const selected = p.id === det.id_insumo ? 'selected' : '';
                        options += `<option value="${p.id}" ${selected}>${p.nombre} (${p.sku})</option>`;
                    }
                });

                const rowHTML = `
                    <div class="ingredient-row" style="display: flex; gap: 10px; align-items: center;" id="ing-row-${idx}">
                        <select class="modern-input ingredient-select" style="flex: 2;" required>
                            ${options}
                        </select>
                        <input type="number" step="0.0001" class="modern-input ingredient-qty" placeholder="Cant. Requerida" style="flex: 1;" value="${det.cantidad_teorica}" required>
                        <input type="number" step="0.01" class="modern-input ingredient-merma" placeholder="% Merma" style="flex: 1;" value="${det.porcentaje_merma_insumo || 0.00}">
                        <button type="button" class="action-btn-danger btn-remove-ing-row" style="padding: 10px 14px;" onclick="document.getElementById('ing-row-${idx}').remove()">
                            <i class="fa-solid fa-xmark"></i>
                        </button>
                    </div>
                `;
                container.insertAdjacentHTML('beforeend', rowHTML);
            });
        } else {
            addRecipeIngredientRow();
        }
    } catch (e) {
        console.error('Error al editar receta:', e);
        alert('Ocurrió un error al cargar la receta.');
    }
}
window.editRecipe = editRecipe;

// Eliminar Receta
async function deleteRecipe(id) {
    if (!confirm('¿Estás seguro de que deseas eliminar esta receta?')) return;
    try {
        const res = await apiFetch(`/formulas/${id}`, { method: 'DELETE' });
        if (res.ok) {
            alert('Receta de cocina eliminada correctamente.');
            await loadRecipesList();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error al eliminar la receta.');
    }
}

// Completar producción (Procesar)
async function procesarOrdenProduccion(id) {
    if (!confirm('¿Deseas completar la preparación de esta orden? Se consumirán los ingredientes de la receta teórica del inventario y se cargará el stock del plato/producto terminado.')) return;
    try {
        const res = await apiFetch(`/produccion/ordenes/${id}/procesar`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ "consumos_reales": null })
        });
        if (res.ok) {
            alert('¡Producción completada! Inventarios actualizados y costos promediados.');
            await loadProductionOrdersList();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error al completar la orden.');
    }
}

// Anular producción
async function anularOrdenProduccion(id) {
    if (!confirm('¿Estás seguro de que deseas anular esta orden de producción? Si está completada, se devolverán los insumos al inventario y se descargará el stock producido.')) return;
    try {
        const res = await apiFetch(`/produccion/ordenes/${id}/anular`, { method: 'POST' });
        if (res.ok) {
            alert('Orden anulada exitosamente.');
            await loadProductionOrdersList();
        } else {
            const err = await res.json();
            alert(`Error: ${err.detail}`);
        }
    } catch (e) {
        alert('Error al anular la orden.');
    }
}


// =====================================================================
// MÓDULO DE PEDIDOS DE MESA (TABLET) Y COCINA (KDS)
// =====================================================================

let tabletSelectedMesa = null;
let tabletOrderCart = [];

async function loadPedidosTabletTab() {
    initTabletEvents();
    await fetchActiveTableOrders();
}

let tabletEventsInitialized = false;
let activeTableOrders = [];

function initTabletEvents() {
    if (tabletEventsInitialized) return;

    document.getElementById('btn-comanda-cerrar-panel')?.addEventListener('click', () => {
        document.getElementById('panel-tablet-comanda').style.display = 'none';
        document.getElementById('tablet-mesas-grid').style.display = 'grid';
        tabletSelectedMesa = null;
        tabletOrderCart = [];
        fetchActiveTableOrders();
    });

    const categoryButtons = document.querySelectorAll('#comanda-categorias-bar .filter-btn');
    categoryButtons.forEach(btn => {
        btn.addEventListener('click', (e) => {
            categoryButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const cat = btn.getAttribute('data-category');
            renderComandaProductsGrid(cat);
        });
    });

    document.getElementById('btn-comanda-enviar-cocina')?.addEventListener('click', async () => {
        await submitTableOrderToKitchen();
    });

    document.getElementById('btn-pos-load-table')?.addEventListener('click', async () => {
        await openPOSLoadTableModal();
    });
    
    document.getElementById('btn-close-load-table-modal')?.addEventListener('click', () => {
        document.getElementById('modal-pos-load-table').classList.remove('active');
    });

    tabletEventsInitialized = true;
}

async function fetchActiveTableOrders() {
    try {
        const res = await apiFetch('/pedidos/mesas/activos');
        if (res.ok) {
            activeTableOrders = await res.json();
        } else {
            activeTableOrders = [];
        }
    } catch (e) {
        console.error('Error fetching active table orders:', e);
        activeTableOrders = [];
    }
    renderTabletMesasGrid();
}

function renderTabletMesasGrid() {
    const grid = document.getElementById('tablet-mesas-grid');
    if (!grid) return;
    grid.innerHTML = '';

    const tables = [];
    for (let i = 1; i <= 12; i++) tables.push(`Mesa ${i}`);
    tables.push("Barra 1", "Barra 2", "Para Llevar");

    tables.forEach(tName => {
        const activeOrder = activeTableOrders.find(o => o.mesa === tName);
        let statusText = 'Libre';
        let badgeColor = 'rgba(255,255,255,0.1)';
        let cardBg = 'var(--bg-surface)';
        let cardBorder = '1px solid var(--border-color)';

        if (activeOrder) {
            if (activeOrder.estado === 'PENDIENTE') {
                statusText = 'Pendiente';
                badgeColor = '#f59e0b';
                cardBorder = '1px solid #f59e0b';
            } else if (activeOrder.estado === 'PREPARANDO') {
                statusText = 'En Cocina';
                badgeColor = '#3b82f6';
                cardBorder = '1px solid #3b82f6';
            } else if (activeOrder.estado === 'LISTO') {
                statusText = 'Listo!';
                badgeColor = '#10b981';
                cardBorder = '1px solid #10b981';
            } else if (activeOrder.estado === 'ENTREGADO') {
                statusText = 'Servido';
                badgeColor = '#8b5cf6';
                cardBorder = '1px solid #8b5cf6';
            }
        }

        const cardHTML = `
            <div class="table-card" style="background: ${cardBg}; border: ${cardBorder}; border-radius: 12px; padding: 20px; text-align: center; cursor: pointer; transition: transform 0.2s;" onclick="selectMesaForComanda('${tName}')">
                <i class="fa-solid fa-utensils" style="font-size: 24px; color: ${statusText === 'Libre' ? 'var(--text-muted)' : badgeColor}; margin-bottom: 10px;"></i>
                <h3 style="margin: 0; font-size: 16px;">${tName}</h3>
                <span class="badge" style="background-color: ${badgeColor}; color: #ffffff; display: inline-block; margin-top: 8px; font-size: 11px; padding: 3px 8px; border-radius: 4px;">
                    ${statusText}
                </span>
                ${activeOrder ? `<div style="font-size: 11px; margin-top: 5px; font-weight: bold; color: var(--primary);">$ ${activeOrder.total.toLocaleString('es-CO')}</div>` : ''}
            </div>
        `;
        grid.insertAdjacentHTML('beforeend', cardHTML);
    });
}

async function selectMesaForComanda(tName) {
    tabletSelectedMesa = tName;
    document.getElementById('comanda-mesa-title').innerText = `Tomando Pedido: ${tName}`;
    
    const activeOrder = activeTableOrders.find(o => o.mesa === tName);
    
    tabletOrderCart = [];
    document.getElementById('comanda-observaciones').value = '';

    if (activeOrder) {
        activeOrder.items.forEach(it => {
            tabletOrderCart.push({
                id: it.id_producto,
                nombre: it.producto_nombre,
                sku: it.sku,
                precio: it.precio_unitario,
                qty: it.cantidad,
                notes: it.notes || ''
            });
        });
        document.getElementById('comanda-observaciones').value = activeOrder.observaciones || '';
    }

    document.getElementById('tablet-mesas-grid').style.display = 'none';
    document.getElementById('panel-tablet-comanda').style.display = 'block';

    await loadProducts(true);
    renderComandaProductsGrid('ALL');
    renderComandaCart();
}

function renderComandaProductsGrid(category = 'ALL') {
    const grid = document.getElementById('comanda-productos-grid');
    if (!grid) return;
    grid.innerHTML = '';

    const orderable = products.filter(p => {
        const t = (p.tipo_item || 'PRODUCTO').toUpperCase();
        return t === 'PRODUCTO_TERMINADO' || t === 'PRODUCTO';
    });

    orderable.forEach(p => {
        const pLinea = (p.linea || 'GENERAL').toUpperCase();
        if (category !== 'ALL') {
            if (category === 'OTROS') {
                if (['COMIDAS', 'BEBIDAS', 'POSTRES'].includes(pLinea)) return;
            } else if (pLinea !== category) {
                return;
            }
        }

        const card = `
            <div class="product-item-card" style="background: rgba(255,255,255,0.01); border: 1px solid var(--border-color); border-radius: 8px; padding: 10px; text-align: center; cursor: pointer;" onclick="addProductIDToComanda(${p.id})">
                <div style="font-weight: bold; font-size: 12px; height: 32px; overflow: hidden; margin-bottom: 5px;">${p.nombre}</div>
                <div style="color: var(--primary); font-weight: bold; font-size: 11px; margin-bottom: 6px;">$ ${p.precio_venta.toLocaleString('es-CO')}</div>
                <button type="button" class="action-btn-primary" style="padding: 4px 8px; font-size: 10px; width: 100%;">Agregar</button>
            </div>
        `;
        grid.insertAdjacentHTML('beforeend', card);
    });
}

function addProductIDToComanda(pId) {
    const p = products.find(prod => prod.id === pId);
    if (!p) return;

    const existing = tabletOrderCart.find(it => it.id === pId);
    if (existing) {
        existing.qty++;
    } else {
        tabletOrderCart.push({
            id: p.id,
            nombre: p.nombre,
            sku: p.sku,
            precio: p.precio_venta,
            qty: 1,
            notes: ''
        });
    }
    renderComandaCart();
}

function removeProductFromComanda(pId) {
    tabletOrderCart = tabletOrderCart.filter(it => it.id !== pId);
    renderComandaCart();
}

function updateComandaQty(pId, qty) {
    const it = tabletOrderCart.find(item => item.id === pId);
    if (it) {
        it.qty = parseFloat(qty);
        if (it.qty <= 0) removeProductFromComanda(pId);
        else renderComandaCart();
    }
}

function updateComandaItemNotes(pId, notes) {
    const it = tabletOrderCart.find(item => item.id === pId);
    if (it) {
        it.notes = notes;
    }
}

function renderComandaCart() {
    const list = document.getElementById('comanda-items-lista');
    if (!list) return;
    list.innerHTML = '';

    let total = 0;

    if (tabletOrderCart.length === 0) {
        list.innerHTML = '<div style="text-align: center; color: var(--text-muted); font-size: 12px; margin-top: 20px;">Sin consumos agregados.</div>';
        document.getElementById('comanda-total').innerText = '$ 0.00';
        return;
    }

    tabletOrderCart.forEach(it => {
        const lineTotal = it.precio * it.qty;
        total += lineTotal;

        const rowHTML = `
            <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--border-color); border-radius: 6px; padding: 10px; display: flex; flex-direction: column; gap: 6px;">
                <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                    <div style="font-weight: 600; font-size: 12px;">${it.nombre}</div>
                    <button type="button" class="btn-remove-ing-row" style="background: none; border: none; color: var(--text-muted); cursor: pointer;" onclick="removeProductFromComanda(${it.id})">&times;</button>
                </div>
                <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px;">
                    <div style="display: flex; align-items: center; gap: 5px;">
                        <input type="number" step="1" style="width: 50px; text-align: center; padding: 3px 5px;" class="modern-input" value="${it.qty}" onchange="updateComandaQty(${it.id}, this.value)">
                        <span style="font-size: 11px; color: var(--text-muted);">x $ ${it.precio.toLocaleString('es-CO')}</span>
                    </div>
                    <div style="font-weight: bold; font-size: 12px; color: var(--primary);">$ ${lineTotal.toLocaleString('es-CO')}</div>
                </div>
                <input type="text" placeholder="Especificaciones (ej: término medio, sin hielo)" value="${it.notes}" class="modern-input" style="font-size: 10px; padding: 3px 6px; width: 100%;" onchange="updateComandaItemNotes(${it.id}, this.value)">
            </div>
        `;
        list.insertAdjacentHTML('beforeend', rowHTML);
    });

    document.getElementById('comanda-total').innerText = `$ ${total.toLocaleString('es-CO', { minimumFractionDigits: 2 })}`;
}

async function submitTableOrderToKitchen() {
    if (tabletOrderCart.length === 0) {
        alert('Por favor agrega productos al pedido antes de enviar a cocina.');
        return;
    }

    const items = tabletOrderCart.map(it => ({
        id_producto: it.id,
        cantidad: it.qty,
        precio_unitario: it.precio,
        notes: it.notes
    }));

    const payload = {
        mesa: tabletSelectedMesa,
        items: items,
        observaciones: document.getElementById('comanda-observaciones').value
    };

    try {
        const res = await apiFetch('/pedidos/mesas', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (res.ok) {
            alert('¡Pedido enviado con éxito a la Cocina!');
            document.getElementById('panel-tablet-comanda').style.display = 'none';
            document.getElementById('tablet-mesas-grid').style.display = 'grid';
            tabletSelectedMesa = null;
            tabletOrderCart = [];
            await fetchActiveTableOrders();
        } else {
            const err = await res.json();
            alert(`Error al registrar pedido: ${err.detail}`);
        }
    } catch (e) {
        alert('Error de red al enviar comanda.');
    }
}

// =====================================================================
// COCINA DISPLAY BOARD (KDS)
// =====================================================================

async function loadCocinaKDSTab() {
    await fetchKitchenOrders();
}

async function fetchKitchenOrders() {
    let orders = [];
    try {
        const res = await apiFetch('/pedidos/mesas/activos');
        if (res.ok) {
            orders = await res.json();
        }
    } catch (e) {
        console.error('Error fetching kitchen orders:', e);
    }
    renderKitchenBoard(orders);
}

function renderKitchenBoard(orders) {
    const board = document.getElementById('cocina-kds-board');
    if (!board) return;
    board.innerHTML = '';

    const kdsOrders = orders.filter(o => o.estado === 'PENDIENTE' || o.estado === 'PREPARANDO' || o.estado === 'LISTO');

    if (kdsOrders.length === 0) {
        board.innerHTML = '<div style="grid-column: 1/-1; text-align: center; color: var(--text-muted); padding: 40px; background: var(--bg-surface); border-radius: 12px; border: 1px dashed var(--border-color);">No hay comandas pendientes en cocina en este momento. ¡Buen trabajo!</div>';
        return;
    }

    kdsOrders.forEach(o => {
        const dateCreated = new Date(o.fecha);
        const diffMs = new Date() - dateCreated;
        const diffMins = Math.floor(diffMs / 60000);
        let timeColor = 'var(--text-muted)';
        if (diffMins >= 10 && diffMins < 20) timeColor = '#f59e0b';
        else if (diffMins >= 20) timeColor = '#ef4444';

        let stateBadgeColor = '#f59e0b';
        if (o.estado === 'PREPARANDO') stateBadgeColor = '#3b82f6';
        else if (o.estado === 'LISTO') stateBadgeColor = '#10b981';

        let itemsHTML = '';
        o.items.forEach(it => {
            let itemStyle = 'display: flex; flex-direction: column; border-bottom: 1px solid var(--border-color); padding-bottom: 8px; margin-bottom: 8px;';
            if (it.estado_item === 'LISTO') {
                itemStyle += 'opacity: 0.5; text-decoration: line-through;';
            }

            itemsHTML += `
                <div style="${itemStyle}">
                    <div style="display: flex; justify-content: space-between; font-weight: bold; font-size: 13px;">
                        <span>${it.cantidad}x ${it.producto_nombre}</span>
                        <div>
                            ${it.estado_item !== 'LISTO' ? `
                                <button class="action-btn-primary" style="padding: 2px 6px; font-size: 10px;" onclick="changeKitchenItemState(${o.id}, ${it.id}, 'LISTO')">Listo</button>
                            ` : '<span style="color: var(--success); font-size: 10px;"><i class="fa-solid fa-check"></i> Listo</span>'}
                        </div>
                    </div>
                    ${it.notas ? `<div style="font-size: 11px; font-style: italic; color: #f59e0b; margin-top: 3px;">Nota: "${it.notes || it.notas}"</div>` : ''}
                </div>
            `;
        });

        const card = `
            <div class="kds-card" style="background: var(--bg-surface); border: 1px solid var(--border-color); border-radius: 12px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); overflow: hidden;">
                <div style="background: rgba(255,255,255,0.03); border-bottom: 1px solid var(--border-color); padding: 15px; display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <h3 style="margin: 0; font-size: 18px; font-weight: 800; color: var(--primary);">${o.mesa}</h3>
                        <small style="color: var(--text-muted); font-size: 10px;">ID Pedido: #${o.id}</small>
                    </div>
                    <span class="badge" style="background-color: ${stateBadgeColor}; color: #ffffff; font-size: 10px; padding: 2px 6px; border-radius: 4px;">
                        ${o.estado}
                    </span>
                </div>
                <div style="padding: 15px; display: flex; flex-direction: column; min-height: 180px;">
                    <div style="flex: 1;">
                        ${itemsHTML}
                    </div>
                    ${o.observaciones ? `<div style="background: rgba(245,158,11,0.05); border: 1px dashed #f59e0b; border-radius: 6px; padding: 8px; font-size: 11px; margin-top: 10px; margin-bottom: 15px;"><strong>Obs:</strong> ${o.observaciones}</div>` : ''}
                    <div style="border-top: 1px solid var(--border-color); padding-top: 12px; display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 12px; color: ${timeColor}; font-weight: bold;"><i class="fa-regular fa-clock"></i> Hace ${diffMins} min</span>
                        <div style="display: flex; gap: 6px;">
                            ${o.estado !== 'LISTO' ? `
                                <button class="action-btn-primary" style="padding: 6px 12px; font-size: 11px;" onclick="changeKitchenOrderState(${o.id}, 'LISTO')">Listo Todo</button>
                            ` : `
                                <button class="action-btn-danger" style="padding: 6px 12px; font-size: 11px;" onclick="changeKitchenOrderState(${o.id}, 'ENTREGADO')">Despachar</button>
                            `}
                        </div>
                    </div>
                </div>
            </div>
        `;
        board.insertAdjacentHTML('beforeend', card);
    });
}

async function changeKitchenItemState(orderId, itemId, newState) {
    try {
        const res = await apiFetch(`/pedidos/mesas/${orderId}/items/${itemId}/estado`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ estado_item: newState })
        });
        if (res.ok) {
            await fetchKitchenOrders();
        }
    } catch (e) {
        console.error('Error updating kitchen item state:', e);
    }
}

async function changeKitchenOrderState(orderId, newState) {
    try {
        const res = await apiFetch(`/pedidos/mesas/${orderId}/estado`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ estado: newState })
        });
        if (res.ok) {
            await fetchKitchenOrders();
        }
    } catch (e) {
        console.error('Error updating kitchen order state:', e);
    }
}

// =====================================================================
// INTEGRACIÓN DE CAJA (POS): CARGAR CONSUMO DE MESA
// =====================================================================

let posActiveOrders = [];

async function openPOSLoadTableModal() {
    try {
        const res = await apiFetch('/pedidos/mesas/activos');
        if (res.ok) {
            posActiveOrders = await res.json();
            
            const list = document.getElementById('pos-active-tables-list');
            if (list) {
                list.innerHTML = '';
                
                const billable = posActiveOrders.filter(o => o.estado !== 'FACTURADO' && o.estado !== 'ANULADO');
                
                if (billable.length === 0) {
                    list.innerHTML = '<div style="text-align: center; color: var(--text-muted); font-size: 13px; padding: 20px;">No hay mesas activas con comandas abiertas.</div>';
                } else {
                    billable.forEach(o => {
                        const row = `
                            <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--border-color); border-radius: 8px; padding: 12px; display: flex; justify-content: space-between; align-items: center; cursor: pointer; transition: background 0.2s;" onclick="importTableOrderToPOS(${o.id})">
                                <div>
                                    <strong style="color: var(--primary); font-size: 14px;">${o.mesa}</strong>
                                    <div style="font-size: 11px; color: var(--text-muted); margin-top: 2px;">Items: ${o.items.length} | Creado: ${o.fecha.split('T')[1]?.split('.')[0] || ''}</div>
                                </div>
                                <div style="text-align: right;">
                                    <div style="font-weight: bold; font-size: 14px; color: var(--primary);">$ ${o.total.toLocaleString('es-CO')}</div>
                                    <span class="badge" style="background: var(--bg-surface-hover); font-size: 9px; padding: 2px 6px;">${o.estado}</span>
                                </div>
                            </div>
                        `;
                        list.insertAdjacentHTML('beforeend', row);
                    });
                }
            }
            
            document.getElementById('modal-pos-load-table').classList.add('active');
        }
    } catch (e) {
        alert('Error de conexión al cargar mesas.');
    }
}

function importTableOrderToPOS(idPedido) {
    const o = posActiveOrders.find(order => order.id === idPedido);
    if (!o) return;

    cart = [];
    loadedTableOrderId = o.id;

    o.items.forEach(it => {
        const match = products.find(p => p.id === it.id_producto);
        if (match) {
            cart.push({
                id: match.id,
                sku: match.sku,
                nombre: match.nombre,
                precio: it.precio_unitario,
                qty: it.cantidad,
                iva_porc: match.porcentaje_iva || 19.0,
                color: match.color || 'GENERAL',
                talla: match.talla || 'UNICA'
            });
        }
    });

    renderCart();
    
    document.getElementById('modal-pos-load-table').classList.remove('active');
    showToast(`Mesa ${o.mesa} cargada al carrito del POS`, 'success');
}

// =====================================================================
// LIVE POLLING SYSTEM (KDS & TABLET REFRESH)
// =====================================================================

let kdsPollInterval = null;

function startKDSLivePolling() {
    if (kdsPollInterval) clearInterval(kdsPollInterval);
    
    kdsPollInterval = setInterval(async () => {
        const activeTabPane = document.querySelector('.tab-pane.active');
        if (!activeTabPane) return;
        
        const activeTabId = activeTabPane.getAttribute('id');
        
        if (activeTabId === 'tab-pos') {
            const activeSubtab = document.querySelector('.pos-subtab-pane.active');
            if (activeSubtab) {
                const subtabId = activeSubtab.getAttribute('id');
                if (subtabId === 'subtab-pos-kds') {
                    await fetchKitchenOrders();
                } else if (subtabId === 'subtab-pos-tablet') {
                    const comandaPanel = document.getElementById('panel-tablet-comanda');
                    if (comandaPanel && comandaPanel.style.display !== 'block') {
                        await fetchActiveTableOrders();
                    }
                }
            }
        }
    }, 5000);
}

// RESPONSIVIDAD DINÁMICA: data-label para tablas en móvil
function makeTablesResponsive() {
    document.querySelectorAll('.app-table').forEach(table => {
        const headers = Array.from(table.querySelectorAll('thead th')).map(th => th.textContent.trim());
        table.querySelectorAll('tbody tr').forEach(row => {
            row.querySelectorAll('td').forEach((td, index) => {
                if (headers[index] && !td.hasAttribute('data-label')) {
                    td.setAttribute('data-label', headers[index]);
                }
            });
        });
    });
}

// Ejecutar cada 1 segundo
setInterval(makeTablesResponsive, 1000);

// Cerrar sidebar al hacer clic afuera en móviles
document.addEventListener('click', (e) => {
    if (window.innerWidth <= 768) {
        const appContainer = document.querySelector('.app-container');
        const sidebar = document.querySelector('.sidebar');
        const toggleBtn = document.getElementById('btn-toggle-sidebar');
        if (appContainer && !appContainer.classList.contains('collapsed')) {
            if (sidebar && !sidebar.contains(e.target) && toggleBtn && !toggleBtn.contains(e.target)) {
                appContainer.classList.add('collapsed');
            }
        }
    }
});

// =====================================================================
// COPILOTO ANALÍTICO IA (FASE 1: TEXT-TO-SQL SOLO LECTURA)
// =====================================================================
function escapeHtmlIA(value) {
    const str = value === null || value === undefined ? '' : String(value);
    return str
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

async function refreshIACopilotStatus() {
    const badge = document.getElementById('ia-mode-badge');
    const configBtn = document.getElementById('btn-ia-config-toggle');
    if (!badge) return;
    try {
        const userStr = localStorage.getItem('gemaerp_user');
        const user = userStr ? JSON.parse(userStr) : null;
        if (configBtn && user && user.rol !== 'ADMIN') {
            configBtn.style.display = 'none';
        } else if (configBtn) {
            configBtn.style.display = 'inline-flex';
            configBtn.style.alignItems = 'center';
            configBtn.style.justifyContent = 'center';
        }
        const resp = await apiFetch('/ia/status');
        if (!resp.ok) return;
        const data = await resp.json();
        badge.textContent = data.gemini_configured ? `Modo Gemini (${data.model})` : 'Modo Local (Solo Lectura)';
    } catch (e) {
        badge.textContent = 'Modo Local';
    }
}

function appendIAMessage(role, htmlContent) {
    const container = document.getElementById('ia-chat-messages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = `ia-msg ${role === 'user' ? 'ia-msg-user' : 'ia-msg-bot'}`;
    div.innerHTML = htmlContent;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
    return div;
}

function renderIABotResponse(data) {
    let html = `<p>${escapeHtmlIA(data.answer || 'Sin respuesta.')}</p>`;
    if (Array.isArray(data.rows) && data.rows.length > 0 && Array.isArray(data.columns)) {
        const headerHtml = data.columns.map(c => `<th>${escapeHtmlIA(c)}</th>`).join('');
        const bodyHtml = data.rows.slice(0, 50).map(row => {
            const cells = data.columns.map(c => `<td>${escapeHtmlIA(row[c])}</td>`).join('');
            return `<tr>${cells}</tr>`;
        }).join('');
        html += `<div class="ia-table-wrap"><table class="ia-mini-table"><thead><tr>${headerHtml}</tr></thead><tbody>${bodyHtml}</tbody></table></div>`;
    }
    if (data.action_draft && data.action_draft.draft_id) {
        const d = data.action_draft;
        const linesHtml = (d.summary_lines || []).map(line => `<li>${escapeHtmlIA(line)}</li>`).join('');
        const warnHtml = (d.warnings || []).map(w => `<div class="ia-draft-warning">⚠ ${escapeHtmlIA(w)}</div>`).join('');
        html += `
            <div class="ia-draft-card" data-draft-id="${escapeHtmlIA(d.draft_id)}">
                <div class="ia-draft-header">
                    <span class="ia-draft-title">${escapeHtmlIA(d.title)}</span>
                    <span class="ia-draft-badge">Requiere aprobación</span>
                </div>
                <ul class="ia-draft-list">${linesHtml}</ul>
                ${warnHtml}
                <div class="ia-draft-actions">
                    <button type="button" class="ia-btn-approve" data-draft-action="approve">✓ Aprobar y Ejecutar</button>
                    <button type="button" class="ia-btn-reject" data-draft-action="reject">Descartar</button>
                </div>
                <div class="ia-draft-status"></div>
            </div>
        `;
    }
    if (data.sql) {
        html += `<details class="ia-sql-details"><summary>Ver consulta SQL segura</summary><pre>${escapeHtmlIA(data.sql)}</pre></details>`;
    }
    const msgEl = appendIAMessage('bot', html);
    if (msgEl && data.action_draft && data.action_draft.draft_id) {
        bindIADraftCardEvents(msgEl, data.action_draft.draft_id);
    }
}

function bindIADraftCardEvents(msgEl, draftId) {
    const card = msgEl.querySelector('.ia-draft-card');
    if (!card) return;
    const approveBtn = card.querySelector('[data-draft-action="approve"]');
    const rejectBtn = card.querySelector('[data-draft-action="reject"]');
    const statusEl = card.querySelector('.ia-draft-status');
    const badgeEl = card.querySelector('.ia-draft-badge');

    const handleAction = async (actionType) => {
        if (approveBtn) approveBtn.disabled = true;
        if (rejectBtn) rejectBtn.disabled = true;
        if (statusEl) statusEl.textContent = 'Procesando...';
        try {
            const resp = await apiFetch(`/ia/actions/${encodeURIComponent(draftId)}/${actionType}`, {
                method: 'POST'
            });
            const res = await resp.json();
            if (statusEl) {
                statusEl.textContent = res.message || '';
                statusEl.style.color = res.success ? '#6ee7b7' : '#fca5a5';
            }
            if (badgeEl && res.status) {
                badgeEl.textContent = res.status;
            }
            if (!res.success && res.allowed !== false) {
                if (approveBtn) approveBtn.disabled = false;
                if (rejectBtn) rejectBtn.disabled = false;
            }
        } catch (err) {
            if (statusEl) {
                statusEl.textContent = `Error: ${err.message}`;
                statusEl.style.color = '#fca5a5';
            }
            if (approveBtn) approveBtn.disabled = false;
            if (rejectBtn) rejectBtn.disabled = false;
        }
    };

    if (approveBtn) approveBtn.addEventListener('click', () => handleAction('approve'));
    if (rejectBtn) rejectBtn.addEventListener('click', () => handleAction('reject'));
}

async function sendIAQuestion(questionText) {
    const q = (questionText || '').trim();
    if (!q) return;
    appendIAMessage('user', escapeHtmlIA(q));
    const loadingEl = appendIAMessage('bot', '<em>Analizando consulta en GemaERP...</em>');
    try {
        const resp = await apiFetch('/ia/ask', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question: q })
        });
        const data = await resp.json();
        if (loadingEl) loadingEl.remove();
        renderIABotResponse(data);
    } catch (err) {
        if (loadingEl) loadingEl.remove();
        appendIAMessage('bot', `<p>No pude conectarme con el Copiloto IA (${escapeHtmlIA(err.message)}).</p>`);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const drawer = document.getElementById('ia-copilot-drawer');
    const openBtn = document.getElementById('btn-open-ia-copilot');
    const closeBtn = document.getElementById('btn-close-ia-copilot');
    const cfgToggle = document.getElementById('btn-ia-config-toggle');
    const cfgPanel = document.getElementById('ia-config-panel');
    const saveCfgBtn = document.getElementById('btn-save-ia-config');
    const form = document.getElementById('form-ia-ask');
    const input = document.getElementById('ia-question-input');

    if (openBtn && drawer) {
        openBtn.addEventListener('click', () => {
            drawer.classList.add('open');
            drawer.setAttribute('aria-hidden', 'false');
            refreshIACopilotStatus();
            if (input) input.focus();
        });
    }
    if (closeBtn && drawer) {
        closeBtn.addEventListener('click', () => {
            drawer.classList.remove('open');
            drawer.setAttribute('aria-hidden', 'true');
        });
    }
    if (cfgToggle && cfgPanel) {
        cfgToggle.addEventListener('click', () => {
            cfgPanel.style.display = cfgPanel.style.display === 'none' ? 'block' : 'none';
        });
    }
    if (saveCfgBtn) {
        saveCfgBtn.addEventListener('click', async () => {
            const keyInput = document.getElementById('ia-gemini-clave');
            const msgEl = document.getElementById('ia-config-msg');
            const keyVal = keyInput ? keyInput.value.trim() : '';
            try {
                const resp = await apiFetch('/ia/config', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ gemini_api_key: keyVal })
                });
                const res = await resp.json();
                if (msgEl) {
                    msgEl.textContent = res.gemini_configured
                        ? `Clave guardada (${res.masked_key}). Modo Gemini activo.`
                        : 'Clave vacía: el asistente seguirá en Modo Local.';
                }
                if (keyInput) keyInput.value = '';
                await refreshIACopilotStatus();
            } catch (e) {
                if (msgEl) msgEl.textContent = 'Error guardando la configuración.';
            }
        });
    }
    document.querySelectorAll('.ia-chip').forEach(btn => {
        btn.addEventListener('click', () => {
            const q = btn.getAttribute('data-q');
            sendIAQuestion(q);
        });
    });
    if (form && input) {
        form.addEventListener('submit', (e) => {
            e.preventDefault();
            const q = input.value;
            input.value = '';
            sendIAQuestion(q);
        });
    }
});



