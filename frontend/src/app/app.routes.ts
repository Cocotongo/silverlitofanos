import { Routes } from '@angular/router';

import { conSesion } from './acceso/acceso.service';

export const routes: Routes = [
  {
    path: 'entrar',
    title: 'Entrar · SilVer',
    loadComponent: () => import('./acceso/entrar').then((m) => m.Entrar),
  },
  {
    // liga pública que se le manda al cliente (sin menú)
    path: 'aprobar/:token',
    title: 'Tu diseño · SilVer',
    loadComponent: () => import('./diseno/aprobar-diseno').then((m) => m.AprobarDiseno),
  },
  {
    // todo lo interno pide sesión (cuando ya hay cuentas)
    path: '',
    canActivateChild: [conSesion],
    children: [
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
        path: 'taller',
        title: 'Taller',
        loadComponent: () => import('./taller/tablero').then((m) => m.TableroTaller),
      },
      {
        path: 'taller/cola',
        title: 'Cola de impresión',
        loadComponent: () => import('./taller/cola').then((m) => m.ColaImpresion),
      },
      {
        path: 'redes',
        title: 'Redes · Publicar',
        loadComponent: () => import('./redes/publicar').then((m) => m.PublicarRedes),
      },
      {
        path: 'redes/responder',
        title: 'Redes · Responder clientes',
        loadComponent: () => import('./redes/responder').then((m) => m.ResponderClientes),
      },
      {
        path: 'redes/conectar',
        title: 'Redes · Conexión con Meta',
        loadComponent: () => import('./redes/conectar').then((m) => m.ConectarMeta),
      },
      {
        path: 'taller/impresoras',
        title: 'Impresoras',
        loadComponent: () => import('./taller/impresoras').then((m) => m.Impresoras),
      },
    ],
  },
  { path: '**', redirectTo: 'ordenes' },
];
