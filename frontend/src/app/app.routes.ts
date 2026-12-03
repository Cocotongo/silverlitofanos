import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', redirectTo: 'ordenes', pathMatch: 'full' },
  { path: 'pedidos', redirectTo: 'ordenes' }, // ligas guardadas de la version anterior
  {
    path: 'ordenes',
    title: 'Órdenes',
    loadComponent: () => import('./ventas/lista-ordenes').then((m) => m.ListaOrdenes),
  },
  {
    path: 'ordenes/nueva',
    title: 'Nueva cotización',
    loadComponent: () => import('./ventas/nueva-orden').then((m) => m.NuevaOrden),
  },
  {
    path: 'ordenes/:id',
    title: 'Orden',
    loadComponent: () => import('./ventas/detalle-orden').then((m) => m.DetalleOrden),
  },
  {
    path: 'ordenes/:id/partidas/nueva',
    title: 'Agregar producto',
    loadComponent: () => import('./partidas/nueva-partida').then((m) => m.NuevaPartida),
  },
  {
    path: 'partidas/:id',
    title: 'Producto',
    loadComponent: () => import('./partidas/detalle-partida').then((m) => m.DetallePartida),
  },
  {
    path: 'letreros/perfiles',
    title: 'Perfiles de letreros',
    loadComponent: () => import('./lineas/letrero/perfiles-led').then((m) => m.PerfilesLed),
  },
  {
    // liga pública que se le manda al cliente (sin menú)
    path: 'aprobar/:token',
    title: 'Tu diseño · SilVer',
    loadComponent: () => import('./diseno/aprobar-diseno').then((m) => m.AprobarDiseno),
  },
  { path: '**', redirectTo: 'ordenes' },
];
