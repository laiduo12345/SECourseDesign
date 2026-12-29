import { expect, it } from 'vitest'
import { articleProgress } from './articleProgress'

it('measures the article viewport independently of the discussion below', () => {
  const at = (top: number) => articleProgress({ top, height: 1800 }, 80, 880)
  expect([at(150), at(80), at(-420), at(-920), at(-2400)]).toEqual([0, 0, 50, 100, 100])
})

it('marks a short post complete when its end is visible', () => {
  expect(articleProgress({top: 150, height: 300}, 100, 600)).toBe(100)
  expect(articleProgress({top: 350, height: 300}, 100, 600)).toBe(0)
})
