import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { DatePipe } from '@angular/common';

import { EstadoOrden, diasPara, esUrgente } from '../ventas/ventas.service';

/** Fecha compromiso con aviso: rojo si faltan 2 días o menos (o ya pasó) y la orden sigue abierta. */
@Component({
  selector: 'app-chip-entrega',
  imports: [DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (fecha(); as f) {
      <span class="entrega" [class.urgente]="urgente()">
        @if (urgente()) { <b>{{ dias()! < 0 ? 'Atrasada' : dias() === 0 ? 'Hoy' : 'Urgente' }}</b> · }
        Entrega {{ f | date: 'EEE d MMM' }}
      </span>
    } @else {
      <span class="entrega sin">Sin fecha de entrega</span>
    }
  `,
  styles: `
    .entrega { font-size: .82rem; color: var(--suave); white-space: nowrap; }
    .entrega.urgente { color: var(--mal); font-weight: 600; }
  `,
})
export class ChipEntrega {
  fecha = input<string | null>(null);
  estado = input.required<EstadoOrden>();
  dias = computed(() => diasPara(this.fecha()));
  urgente = computed(() => esUrgente({ estado: this.estado(), fecha_compromiso: this.fecha() }));
}
