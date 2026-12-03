import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { ESTADOS_ORDEN, EstadoOrden } from '../ventas/ventas.service';

/** Estado comercial de una orden: color + texto (nunca solo color). */
@Component({
  selector: 'app-chip-orden',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<span class="estado {{ estado() }}">{{ texto() }}</span>`,
})
export class ChipOrden {
  estado = input.required<EstadoOrden>();
  texto = computed(() => ESTADOS_ORDEN.find((e) => e.id === this.estado())?.nombre ?? this.estado());
}
