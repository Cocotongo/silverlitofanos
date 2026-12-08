import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { mensajeError } from '../partidas/partidas.service';
import { Impresora, TallerService } from './taller.service';

type Campo = 'nombre' | 'cama_x' | 'cama_y' | 'cama_z' | 'gramos_hora' | 'multicolor' | 'activa';

/** Alta y ajuste de impresoras. Los gramos por hora sirven para estimar cuánto tarda cada trabajo. */
@Component({
  selector: 'app-impresoras',
  imports: [RouterLink, ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="encabezado">
      <h1>Impresoras</h1>
      <a class="boton secundario" routerLink="/taller/cola">← Cola de impresión</a>
    </div>
    <p class="ayuda">Los cambios se guardan al salir de cada campo. «g/h» es cuántos gramos imprime en una hora con
      tu perfil normal; con eso se calculan las horas de la cola. Una impresora inactiva no recibe trabajos nuevos.</p>

    @if (error()) { <p class="error" role="alert">{{ error() }}</p> }

    <div class="lista" [class.cargando]="cargando()">
      @for (i of impresoras(); track i.id) {
        <article class="tarjeta fila" [class.inactiva]="!i.activa">
          <label class="nombre">Nombre
            <input [value]="i.nombre" (change)="cambiar(i, 'nombre', $any($event.target).value)" />
          </label>
          <label>Cama X (mm)<input type="number" min="1" [value]="i.cama_x" (change)="cambiar(i, 'cama_x', $any($event.target).valueAsNumber)" /></label>
          <label>Cama Y (mm)<input type="number" min="1" [value]="i.cama_y" (change)="cambiar(i, 'cama_y', $any($event.target).valueAsNumber)" /></label>
          <label>Alto Z (mm)<input type="number" min="1" [value]="i.cama_z" (change)="cambiar(i, 'cama_z', $any($event.target).valueAsNumber)" /></label>
          <label>g/h<input type="number" min="1" step="0.5" [value]="i.gramos_hora" (change)="cambiar(i, 'gramos_hora', $any($event.target).valueAsNumber)" /></label>
          <label class="check"><input type="checkbox" [checked]="i.multicolor" (change)="cambiar(i, 'multicolor', $any($event.target).checked)" /> Multicolor (AMS)</label>
          <label class="check"><input type="checkbox" [checked]="i.activa" (change)="cambiar(i, 'activa', $any($event.target).checked)" /> Activa</label>
          @if (guardando() === i.id) { <small class="guardando">Guardando…</small> }
        </article>
      } @empty {
        @if (!cargando()) { <p class="ayuda">Aún no hay impresoras.</p> }
      }
    </div>

    <form class="tarjeta nueva" [formGroup]="forma" (ngSubmit)="crear()">
      <h2>Agregar impresora</h2>
      <div class="fila">
        <label class="nombre">Nombre<input formControlName="nombre" placeholder="p. ej. Ender-3 S1" /></label>
        <label>Cama X (mm)<input type="number" formControlName="cama_x" /></label>
        <label>Cama Y (mm)<input type="number" formControlName="cama_y" /></label>
        <label>Alto Z (mm)<input type="number" formControlName="cama_z" /></label>
        <label>g/h<input type="number" step="0.5" formControlName="gramos_hora" /></label>
        <label class="check"><input type="checkbox" formControlName="multicolor" /> Multicolor (AMS)</label>
        <button type="submit" [disabled]="forma.invalid || creando()">{{ creando() ? 'Guardando…' : 'Agregar' }}</button>
      </div>
    </form>
  `,
  styles: `
    .encabezado { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .encabezado h1 { margin: 0; }
    .ayuda { color: var(--suave); max-width: 70ch; }
    .lista { display: grid; gap: 10px; margin: 16px 0; }
    .lista.cargando { opacity: .7; }
    .fila { display: grid; grid-template-columns: 2fr repeat(4, minmax(80px, 1fr)) auto auto auto; gap: 10px; align-items: end; }
    .fila label { margin: 0; }
    .fila input { margin-top: 4px; }
    .check { display: flex; align-items: center; gap: 6px; white-space: nowrap; padding-bottom: 10px; }
    .check input { width: auto; margin: 0; }
    .inactiva { opacity: .6; }
    .guardando { color: var(--suave); padding-bottom: 10px; }
    .nueva h2 { font-size: 1rem; margin: 0 0 10px; }
    @media (max-width: 800px) {
      .fila { grid-template-columns: repeat(2, 1fr); }
      .nombre { grid-column: 1 / -1; }
    }
  `,
})
export class Impresoras implements OnInit {
  private taller = inject(TallerService);
  private fb = inject(NonNullableFormBuilder);

  impresoras = signal<Impresora[]>([]);
  cargando = signal(true);
  error = signal('');
  guardando = signal<number | null>(null);
  creando = signal(false);

  forma = this.fb.group({
    nombre: ['', [Validators.required, Validators.maxLength(80)]],
    cama_x: [220, [Validators.required, Validators.min(1)]],
    cama_y: [220, [Validators.required, Validators.min(1)]],
    cama_z: [240, [Validators.required, Validators.min(1)]],
    gramos_hora: [12, [Validators.required, Validators.min(0.5)]],
    multicolor: [false],
  });

  ngOnInit() {
    this.taller.impresoras().subscribe({
      next: (l) => {
        this.impresoras.set(l);
        this.cargando.set(false);
      },
      error: (e) => {
        this.error.set(mensajeError(e, 'No se pudieron cargar las impresoras.'));
        this.cargando.set(false);
      },
    });
  }

  cambiar(i: Impresora, campo: Campo, valor: string | number | boolean) {
    if (typeof valor === 'number' && !(valor > 0)) return; // vacío o inválido: no se manda
    if (campo === 'nombre' && !String(valor).trim()) return;
    if (i[campo] === valor) return;
    this.guardando.set(i.id);
    this.error.set('');
    this.taller.cambiarImpresora(i.id, { [campo]: valor }).subscribe({
      next: (nueva) => {
        this.impresoras.update((l) => l.map((x) => (x.id === nueva.id ? nueva : x)));
        this.guardando.set(null);
      },
      error: (e) => {
        this.error.set(mensajeError(e, 'No se pudo guardar la impresora.'));
        this.guardando.set(null);
        // re-pinta con el valor guardado
        this.impresoras.update((l) => [...l]);
      },
    });
  }

  crear() {
    if (this.forma.invalid) return;
    this.creando.set(true);
    this.error.set('');
    this.taller.crearImpresora({ ...this.forma.getRawValue(), activa: true }).subscribe({
      next: (i) => {
        this.impresoras.update((l) => [...l, i]);
        this.forma.reset();
        this.creando.set(false);
      },
      error: (e) => {
        this.error.set(mensajeError(e, 'No se pudo agregar la impresora.'));
        this.creando.set(false);
      },
    });
  }
}
