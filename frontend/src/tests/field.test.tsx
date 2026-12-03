import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { Field, Input, Select, Textarea } from '@/components/ui/Field';

afterEach(cleanup);

it('connects labels and hints to inputs, textareas and selects', () => {
  render(<>
    <Field label="Email" hint="Your account email"><Input type="email" /></Field>
    <Field label="Description"><Textarea id="description" /></Field>
    <Field label="Language"><Select><option>English</option></Select></Field>
  </>);
  expect(screen.getByLabelText('Email')).toHaveAccessibleDescription('Your account email');
  expect(screen.getByLabelText('Description')).toHaveAttribute('id', 'description');
  expect(screen.getByLabelText('Language')).toHaveRole('combobox');
});
