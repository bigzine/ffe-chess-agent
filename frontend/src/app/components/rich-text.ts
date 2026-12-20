import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, input } from '@angular/core';

import { parseRichText } from '../core/rich-text';

@Component({
  selector: 'app-rich-text',
  imports: [NgTemplateOutlet],
  template: `
    <ng-template #inline let-parts>@for (part of parts; track $index) {@switch (part.style) {@case ('bold') {<strong>{{ part.text }}</strong>}@case ('italic') {<em>{{ part.text }}</em>}@default {{{ part.text }}}}}</ng-template>
    @for (block of blocks(); track $index) {
      @switch (block.type) {
        @case ('heading') { <h3><ng-container *ngTemplateOutlet="inline; context: { $implicit: block.lines[0] }" /></h3> }
        @case ('bullets') { <ul>@for (line of block.lines; track $index) { <li><ng-container *ngTemplateOutlet="inline; context: { $implicit: line }" /></li> }</ul> }
        @case ('numbers') { <ol>@for (line of block.lines; track $index) { <li><ng-container *ngTemplateOutlet="inline; context: { $implicit: line }" /></li> }</ol> }
        @default { <p>@for (line of block.lines; track $index) {@if ($index) { <br> }<ng-container *ngTemplateOutlet="inline; context: { $implicit: line }" />}</p> }
      }
    }
  `,
  styles: `
    :host { display: block; line-height: 1.55; }
    p, ul, ol { margin: 0 0 10px; }
    ul, ol { padding-left: 20px; }
    li { margin-bottom: 4px; }
    h3 { margin: 14px 0 6px; font-size: 16px; }
    :host > :last-child { margin-bottom: 0; }
  `,
})
export class RichText {
  readonly text = input.required<string>();
  protected readonly blocks = computed(() => parseRichText(this.text()));
}
