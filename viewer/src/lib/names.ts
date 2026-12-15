// What a document's last good PDF prints for each label and citation key, given to every fragment of LaTeX drawn under the component that gives it, so a statement shown from source reads as that document prints it.
import { getContext, setContext } from 'svelte';
import type { Names } from './tex';

const NAMES = Symbol('names');

/** Give what stands under this component the names `of` returns. */
export const giveNames = (of: () => Names): void => void setContext(NAMES, of);

/** The names given above this component, as a function to call where they are used; none given, none. */
export const namesHere = (): (() => Names) => getContext<(() => Names) | undefined>(NAMES) ?? (() => ({}));
