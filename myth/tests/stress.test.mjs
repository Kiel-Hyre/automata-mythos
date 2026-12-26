// Every other test that runs programs once more, but now unused memory is looked
// for at every chance, and written over. So using it after that goes wrong.
// memory.test.mjs isn't here, it does so by itself.
process.env.MYTH_WAY = 'stressed';

for (const name of ['run', 'safety', 'summon', 'examples', 'library']) await import(`./${name}.test.mjs`);
