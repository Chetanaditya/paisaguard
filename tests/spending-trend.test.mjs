import test from 'node:test'
import assert from 'node:assert/strict'
import { spendingTrend } from '../src/features/dashboard/trend.ts'
import { percentageChange } from '../src/features/dashboard/money.ts'

const full = [{start:'2024-01-01',end:'2024-03-31'}]
const pair = (before, after) => [{month:'2024-01',amount:before},{month:'2024-02',amount:after}]

test('exact trend percentages, including zero and large INR amounts', () => {
  assert.equal(percentageChange('2215.00','2115.00'),'4.73')
  assert.equal(percentageChange('599','499'),'20.04')
  assert.equal(percentageChange('0','499'),'-100.00')
  assert.equal(percentageChange('499','0'),null)
  assert.equal(percentageChange('100000000000000000000.01','100000000000000000000.00'),'0.00')
  const trend = spendingTrend(pair('100000000000000000000.02','100000000000000000000.01'), full, '2024-02-29', [])
  assert.equal(trend.amount,'0.01')
  assert.equal(trend.direction,'decreased')
  assert.equal(spendingTrend(pair('0','100'), full, '2024-02-29', []).percent,null)
  assert.equal(spendingTrend(pair('100','0'), full, '2024-02-29', []).percent,'100.00')
})

test('requires consecutive observed months and full continuous coverage through the reference date', () => {
  const observations = pair('100','90')
  const check = (observed, coverage = full, through = '2024-03-31') => spendingTrend(observed, coverage, through, [])
  assert.equal(check(observations.slice(0,1)),null)
  assert.equal(check([observations[0],{month:'2024-03',amount:'91'}]),null)
  assert.equal(check([...observations,{month:'2024-03',amount:null}]),null)
  assert.equal(check(observations,full,'2024-02-28'),null)
  assert.equal(check(observations,[{start:'2024-01-02',end:'2024-02-29'}]),null)
  assert.equal(check(observations,[{start:'2024-01-01',end:'2024-02-27'},{start:'2024-02-29',end:'2024-03-31'}]),null)
  assert.equal(check(observations,[{start:'2024-01-01',end:'2024-02-27'},{start:'2024-02-28',end:'2024-03-31'}]).amount,'10.00')
})

test('isolates same-period payment changes as observations without attributing the total', () => {
  const changes = [
    {subject:'a',date:'2024-02-02',change:'2.00'}, {subject:'b',date:'2024-02-04',change:'10.00'},
    {subject:'c',date:'2024-01-02',change:'10.00'}, {subject:'d',date:'2024-02-03',change:'-1.00'},
  ]
  const trend = spendingTrend(pair('100','110'),full,'2024-02-29',changes)
  assert.deepEqual(trend.observations,[{subject:'a',amount:'2.00'},{subject:'b',amount:'10.00'}])
  assert.deepEqual(spendingTrend(pair('100','100'),full,'2024-02-29',changes).observations,[])
})
