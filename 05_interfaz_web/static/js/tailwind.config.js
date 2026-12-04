// Colores del árbol del logo del Colegio Fielding Bolivia.
// Este archivo lo comparten todas las plantillas (base.html y login.html),
// así los colores se definen en UN solo lugar.
// Se carga DESPUÉS de https://cdn.tailwindcss.com
tailwind.config = {
    theme: {
        extend: {
            colors: {
                verde: { claro: '#E8F3E8', DEFAULT: '#2E7D32', medio: '#24632A', oscuro: '#1B3A1D' },
                sol:   { claro: '#FFF6D1', DEFAULT: '#F9D857', oscuro: '#B89A1E' },
                hoja:  { claro: '#F2F3EE', DEFAULT: '#C5C9B8' },
                tinta: '#4D4D4D'
            },
            fontFamily: { sans: ['Segoe UI', 'system-ui', 'sans-serif'] }
        }
    }
};
