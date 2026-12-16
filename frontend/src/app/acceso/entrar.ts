import { ChangeDetectionStrategy, Component, inject, input, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';

import { mensajeError } from '../partidas/partidas.service';
import { AccesoService, destinoSeguro } from './acceso.service';

/** Pantalla de entrada: usuario y contraseña. La sesión dura 30 días en este dispositivo. */
@Component({
  selector: 'app-entrar',
  imports: [ReactiveFormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <form class="tarjeta caja" [formGroup]="forma" (ngSubmit)="entrar()" novalidate>
      <h1 class="marca">Sil<span>Ver</span></h1>
      <p class="sub">Entra con tu usuario del taller.</p>
      <label>Usuario
        <input formControlName="usuario" autocomplete="username" autocapitalize="none" spellcheck="false" autofocus />
      </label>
      <label>Contraseña
        <div class="clave">
          <input formControlName="clave" [type]="ver() ? 'text' : 'password'" autocomplete="current-password" />
          <button type="button" class="secundario" (click)="ver.set(!ver())"
                  [attr.aria-label]="ver() ? 'Ocultar contraseña' : 'Mostrar contraseña'">{{ ver() ? 'Ocultar' : 'Ver' }}</button>
        </div>
      </label>
      @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
      <button type="submit" class="entrar" [disabled]="forma.invalid || entrando()">
        {{ entrando() ? 'Entrando…' : 'Entrar' }}</button>
      <p class="nota">La sesión dura 30 días en este dispositivo.</p>
    </form>
  `,
  styles: `
    :host { display: grid; place-items: center; min-height: calc(100dvh - 40px); }
    .caja { width: min(380px, 100%); display: grid; gap: 14px; padding: 28px 24px; }
    .marca { margin: 0; font-size: 1.8rem; text-align: center; }
    .marca span { color: var(--acento); }
    .sub, .nota { margin: 0; color: var(--suave); text-align: center; font-size: .9rem; }
    label { margin: 0; display: grid; gap: 6px; }
    .clave { display: flex; gap: 6px; }
    .clave button { flex: none; }
    .entrar { min-height: 48px; font-size: 1.05rem; }
    .error { margin: 0; }
  `,
})
export class Entrar {
  private acceso = inject(AccesoService);
  private router = inject(Router);
  volver = input<string>();

  ver = signal(false);
  entrando = signal(false);
  error = signal('');
  forma = inject(NonNullableFormBuilder).group({
    usuario: ['', Validators.required],
    clave: ['', Validators.required],
  });

  entrar() {
    if (this.forma.invalid) return;
    const { usuario, clave } = this.forma.getRawValue();
    this.entrando.set(true);
    this.error.set('');
    this.acceso.entrar(usuario, clave).subscribe({
      next: () => this.router.navigateByUrl(destinoSeguro(this.volver())),
      error: (e) => {
        this.entrando.set(false);
        this.forma.controls.clave.reset();
        this.error.set(e?.status === 0 ? 'No hay conexión con el servidor.' : mensajeError(e, 'No se pudo entrar.'));
      },
    });
  }
}
