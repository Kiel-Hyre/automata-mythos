// Every program in the documents has to work, and to show what the text says.
import { readdirSync, readFileSync } from 'node:fs';
import * as path from 'node:path';
import { Files, quests } from '../page.mjs';
import { check, compile, describe, equal, ok, olympus, play, ROOT, test } from './tools.mjs';

const BLOCK = /```mythos\r?\n([\s\S]*?)```/g;
const FILE_NAME = /^\?\? ([\w/]+)\.myth\n/;
const SHOWS = /ECHO\(.*\);.*?(?:\?\? *(.*))?$/gm;

const docs = path.join(ROOT, 'docs');
const documents = [path.join(ROOT, 'README.md'),
  ...readdirSync(docs).filter(name => name.endsWith('.md')).map(name => path.join(docs, name))];

function checkBlock(given, files) {
  let block = given;
  // The same choice as in web/src/guide.js, where these open in the editor
  if (!block.includes('OLYMPUS |<|')) {
    if (FILE_NAME.test(block) || /^(QUEST|CHEST)\b/m.test(block)) {
      equal(check(block, 'main', files).errors, [], block);
      return;
    }
    block = olympus(block);
  }
  equal(compile(block, 'main', files).errors, [], block);
  const saved = quests(new Files());
  const { error, output } = play(block, ['20'], { files, call: (name, values) => saved[name](...values) });
  equal(error, null, block);
  const shown = [...block.matchAll(SHOWS)].map(found => found[1]);
  if (shown.every(Boolean) && shown.length) equal(output.join(' '), shown.join(' '), block);
}

describe('Docs', () => {
  let count = 0;
  for (const file of documents) {
    test(path.basename(file), () => {
      const text = readFileSync(file, 'utf8').replaceAll('\r\n', '\n');
      const blocks = [...text.matchAll(BLOCK)].map(found => found[1]);
      // A block that starts with ?? heroes.myth is a file for the others
      const files = Object.fromEntries(blocks.filter(block => FILE_NAME.test(block)).map(block => [FILE_NAME.exec(block)[1].replaceAll('/', '.'), block]));
      for (const block of blocks) checkBlock(block, files);
      count += blocks.length;
    });
  }
  test('there are enough of them', () => ok(count > 30));
});
