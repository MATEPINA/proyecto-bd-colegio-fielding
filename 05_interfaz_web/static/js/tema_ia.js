// ==========================================================================
// tema_ia.js - Parte JavaScript del estilo "IA" (va con static/css/tema_ia.css).
// Se carga DESPUÉS de tailwind.config.js.
// 1) Algunos colores del colegio pasan a ser VARIABLES CSS (--ia-...):
//    en pantalla valen tonos para fondo oscuro; al imprimir, los originales.
// 2) Crea las partículas de luz del fondo (si la página tiene #particulas).
// ==========================================================================
(function () {
    const variable = (nombre) => `rgb(var(--ia-${nombre}) / <alpha-value>)`;
    const c = tailwind.config.theme.extend.colors;
    c.tinta       = variable('tinta');
    c.hoja        = { claro: variable('hoja-claro'), DEFAULT: variable('hoja') };
    c.verde.claro = variable('verde-claro');
    c.sol.claro   = variable('sol-claro');
    c.sol.oscuro  = variable('sol-oscuro');

    // Partículas: 14 puntitos con tamaño, lugar y velocidad al azar
    document.addEventListener('DOMContentLoaded', () => {
        const capa = document.getElementById('particulas');
        if (!capa) return;
        for (let i = 0; i < 14; i++) {
            const p = document.createElement('span');
            const tam = 2 + Math.random() * 2.5;
            p.className = 'particula';
            p.style.width = p.style.height = tam + 'px';
            p.style.left = Math.random() * 100 + '%';
            p.style.animationDuration = 14 + Math.random() * 16 + 's';
            p.style.animationDelay = -Math.random() * 25 + 's';
            capa.appendChild(p);
        }
    });
})();
