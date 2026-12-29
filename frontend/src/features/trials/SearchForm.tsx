import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { z } from 'zod'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { SelectField } from '../../components/SelectField'
import { TextField } from '../../components/TextField'
import { useCities, type TrialSearch } from './useTrials'

// Form fields are always text. This checks them and turns them into a search,
// where an empty field is left out.
const schema = z
  .object({
    condition: z
      .string()
      .trim()
      .min(2, 'Enter a condition, like type 2 diabetes.')
      .max(200, 'Use at most 200 characters.')
      .regex(/\p{L}/u, 'Enter a condition, like type 2 diabetes.'),
    age: z
      .string()
      .trim()
      .refine((age) => /^\d{0,3}$/.test(age) && Number(age) <= 120, 'Enter an age from 0 to 120.'),
    sex: z.enum(['', 'FEMALE', 'MALE']),
    city: z.string(),
    radius: z.string(),
  })
  .transform(({ condition, age, sex, city, radius }): TrialSearch => ({
    condition,
    ...(age && { age: Number(age) }),
    ...(sex && { sex }),
    ...(city && { city, radius_miles: Number(radius) }),
  }))

type Props = { initial: TrialSearch | null; searching: boolean; onSearch: (search: TrialSearch) => void }

export function SearchForm({ initial, searching, onSearch }: Props) {
  const cities = useCities()
  const { register, handleSubmit, formState, control } = useForm<z.input<typeof schema>, unknown, TrialSearch>({
    resolver: zodResolver(schema),
    defaultValues: {
      condition: initial?.condition ?? '',
      age: initial?.age?.toString() ?? '',
      sex: initial?.sex ?? '',
      city: initial?.city ?? '',
      radius: String(initial?.radius_miles ?? 50),
    },
  })
  const city = useWatch({ control, name: 'city' })

  return (
    <form
      noValidate
      className="space-y-5 rounded-xl border border-line bg-white p-5"
      onSubmit={handleSubmit(onSearch)}
    >
      <TextField
        label="Condition"
        placeholder="Type 2 diabetes"
        error={formState.errors.condition?.message}
        {...register('condition')}
      />
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        <TextField
          label="Age"
          inputMode="numeric"
          autoComplete="off"
          error={formState.errors.age?.message}
          {...register('age')}
        />
        <SelectField label="Sex" {...register('sex')}>
          <option value="">Any</option>
          <option value="FEMALE">Female</option>
          <option value="MALE">Male</option>
        </SelectField>
        <SelectField label="Near" {...register('city')}>
          <option value="">Anywhere</option>
          {/* Until the list has loaded, the chosen city is the only one we know. */}
          {(cities.data ?? (city ? [city] : [])).map((name) => <option key={name}>{name}</option>)}
        </SelectField>
        <SelectField label="Within" disabled={!city} {...register('radius')}>
          {[25, 50, 100, 250].map((miles) => (
            <option key={miles} value={miles}>
              {miles} miles
            </option>
          ))}
        </SelectField>
      </div>
      {cities.error && <Alert>We couldn’t load the list of cities. {cities.error.message}</Alert>}
      <Button type="submit" disabled={searching}>
        {searching ? 'Searching…' : 'Search trials'}
      </Button>
    </form>
  )
}
