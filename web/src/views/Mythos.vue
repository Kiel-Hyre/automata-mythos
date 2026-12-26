<template>
  <div class="page">
    <header class="bar">
      <img
        :src="require('@/assets/logo - mythosv2.png')"
        class="logo"
        alt="Mythos"
      />
      <v-menu v-for="menu in menus" :key="menu.name" offset-y>
        <template #activator="{ on, attrs }">
          <v-btn text class="menu-button" v-bind="attrs" v-on="on">
            {{ menu.name }}
          </v-btn>
        </template>
        <v-list dense min-width="200">
          <v-list-item
            v-for="item in menu.items"
            :key="item.name"
            @click="item.action"
          >
            <v-list-item-title v-text="item.name" />
            <span
              v-if="item.shortcut"
              class="shortcut"
              v-text="item.shortcut"
            />
          </v-list-item>
        </v-list>
      </v-menu>
      <v-spacer />
      <v-btn
        text
        class="menu-button"
        title="Tidy the spacing (Shift+Alt+F)"
        aria-label="Format"
        :loading="formatting"
        @click="format"
      >
        <v-icon size="13" class="only-narrow">fa-align-left</v-icon>
        <span class="only-wide">Format</span>
      </v-btn>
      <v-btn
        outlined
        class="menu-button"
        title="Compile without running"
        aria-label="Compile"
        :loading="compiling && !willRun"
        @click="compile"
      >
        <v-icon size="13" class="only-narrow">fa-hammer</v-icon>
        <span class="only-wide">Compile</span>
      </v-btn>
      <v-btn
        v-if="running"
        key="stop"
        class="run"
        color="error"
        depressed
        light
        @click="stop"
      >
        <v-icon left size="12">fa-stop</v-icon>Stop
      </v-btn>
      <v-btn
        v-else
        key="run"
        class="run"
        color="primary"
        depressed
        light
        title="Compile and run (Ctrl+Enter)"
        :loading="compiling && willRun"
        @click="run"
      >
        <v-icon left size="12">fa-play</v-icon>Run
      </v-btn>
    </header>

    <split-panes
      tag="main"
      name="files-width"
      label="Size of the list of files"
      class="panes"
      :hide-first="!showFiles"
      :initial="16"
      :min="8"
      min-width="150px"
    >
      <file-list
        slot="first"
        :files="files"
        :active-id="activeId"
        :saved="Object.keys(saved).sort()"
        @show="openFromList"
        @show-saved="shown = $event"
        @rename="askName"
        @rename-folder="askFolder"
        @move="move"
        @delete="remove([$event])"
        @delete-folder="remove(filesIn($event), $event)"
        @new="askName(null, $event)"
      />
      <split-panes
        slot="second"
        name="split"
        label="Size of the editor"
        class="panes"
        :stacked="isStacked"
        :initial="isStacked ? 60 : 50"
      >
        <section slot="first" class="pane" aria-label="Editor">
          <div class="pane-bar">
            <button
              type="button"
              class="bar-icon"
              :title="showFiles ? 'Hide the files' : 'Show the files'"
              :aria-label="showFiles ? 'Hide the files' : 'Show the files'"
              :aria-expanded="String(showFiles)"
              @click="toggleFiles"
            >
              <v-icon size="14">{{
                showFiles ? "fa-folder-open" : "fa-folder"
              }}</v-icon>
            </button>
            <file-tabs
              :files="openFiles"
              :active-id="activeId"
              @show="show"
              @rename="askName"
              @close="close"
            />
            <span class="position mx-4">
              Ln {{ cursor.line }}, Col {{ cursor.column }}
            </span>
          </div>
          <div class="pane-body">
            <codemirror
              ref="codemirror"
              v-model="code"
              :options="cmOptions"
              @cursorActivity="onCursor"
              @inputRead="suggestWhileTyping"
              @scroll="hideParameters"
              @blur="hideParameters"
            />
          </div>
        </section>

        <section slot="second" class="pane" aria-label="Results">
          <div class="pane-bar">
            <v-tabs
              ref="tabs"
              v-model="tab"
              class="pane-tabs"
              height="40"
              background-color="transparent"
            >
              <v-tab>Terminal</v-tab>
              <v-tab>
                Problems
                <span
                  v-if="problems.length"
                  class="count"
                  :class="errors.length ? 'count-error' : 'count-warning'"
                  v-text="problems.length"
                />
              </v-tab>
              <v-tab>Tokens</v-tab>
              <v-tab>WebAssembly</v-tab>
              <v-tab>Guide</v-tab>
            </v-tabs>
            <button
              v-if="!isNarrow"
              type="button"
              class="bar-icon"
              :title="isStacked ? 'Move to the right' : 'Move to the bottom'"
              :aria-label="
                isStacked ? 'Move to the right' : 'Move to the bottom'
              "
              @click="moveResults"
            >
              <span class="dock-icon" :class="{ bottom: !isStacked }" />
            </button>
          </div>
          <div class="pane-body">
            <terminal
              v-show="tab === 0"
              ref="terminal"
              :lines="lines"
              :status="status"
              :paths="paths"
              :example="`myth ${pathOf(mainToRun)} --run`"
              :is-quiet="isTyped"
              @answer="answer"
              @command="type"
              @options="print([{ kind: 'note', text: $event.join('   ') }])"
              @stop="stop"
              @locate="locate"
            />

            <div v-if="tab === 1" class="scroll">
              <p v-if="!problems.length" class="empty">No problems found.</p>
              <button
                v-for="(problem, index) in problems"
                :key="index"
                type="button"
                class="problem"
                @click="locate(problem)"
              >
                <v-icon
                  size="14"
                  :color="problem.code === 'warning' ? 'warning' : 'error'"
                  :aria-label="problem.code === 'warning' ? 'Warning' : 'Error'"
                >
                  {{
                    problem.code === "warning"
                      ? "fa-exclamation-triangle"
                      : "fa-times-circle"
                  }}
                </v-icon>
                <span class="problem-text" v-text="problem.message" />
                <span v-if="problem.line" class="position">
                  <template v-if="problem.file !== file.name"
                    >{{ pathOf(problem.file) }},
                  </template>
                  Ln {{ problem.line }}, Col {{ problem.char_line }}
                </span>
              </button>
            </div>

            <div v-if="tab === 2" class="scroll">
              <p v-if="!tokens.length" class="empty">
                Run your myth to see the tokens the lexer finds in it.
              </p>
              <table v-else class="tokens">
                <thead>
                  <tr>
                    <th>Line</th>
                    <th>Text</th>
                    <th>Token</th>
                    <th>Meaning</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(token, index) in tokens"
                    :key="index"
                    @click="
                      locate({ ...token, file: mainName, line: token.lineno })
                    "
                  >
                    <td v-text="token.lineno" />
                    <td class="code" v-text="token.value" />
                    <td class="code" v-text="token.type" />
                    <td v-text="token.description" />
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-if="tab === 3" class="scroll" tabindex="0">
              <p v-if="!wat" class="empty">
                Run a myth without errors to see the WebAssembly it becomes.
              </p>
              <pre v-else class="code px-4 py-3" v-text="wat" />
            </div>

            <!-- Stays once it was opened, so you can go on where you were -->
            <guide
              v-if="isGuideOpened"
              v-show="tab === 4"
              ref="guide"
              :documents="documents"
              :document="guide.document"
              :section="guide.section"
              @go="openGuide"
              @open="openExample"
            />
          </div>
        </section>
      </split-panes>
    </split-panes>

    <input
      ref="fileUpload"
      type="file"
      accept=".myth,.txt,.csv,.json"
      multiple
      class="d-none"
      @change="uploadFiles"
    />
    <v-snackbar v-model="showNotice" timeout="2000">{{ notice }}</v-snackbar>
    <v-dialog v-model="showNaming" width="420">
      <v-card>
        <v-form @submit.prevent="nameFile">
          <v-card-title>{{ namingTitle }}</v-card-title>
          <v-card-text>
            <v-text-field
              v-if="showNaming"
              v-model="newName"
              autofocus
              filled
              :label="renamedFolder ? 'Name of the folder' : 'File name'"
              :suffix="renamedFolder ? '' : '.myth'"
              maxlength="100"
              persistent-hint
              :hint="
                renamedFolder
                  ? 'The SUMMONs of your other files change along'
                  : `Use it in other files with SUMMON &quot;${toName(
                      newName
                    )}&quot;; and put a / in the name for a folder`
              "
              :error-messages="newName ? nameProblem : ''"
            />
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <v-btn text class="text-none" @click="showNaming = false">
              Cancel
            </v-btn>
            <v-btn
              type="submit"
              color="primary"
              class="text-none"
              depressed
              light
              :disabled="Boolean(nameProblem)"
            >
              {{ renamed || renamedFolder ? "Rename" : "Create" }}
            </v-btn>
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>
    <v-dialog :value="Boolean(shown)" width="640" @input="shown = ''">
      <v-card v-if="shown">
        <v-card-title>{{ shown }}</v-card-title>
        <v-card-text>
          <pre
            v-if="saved[shown]"
            class="saved-text"
            tabindex="0"
            v-text="saved[shown]"
          />
          <p v-else class="empty">This file is empty.</p>
        </v-card-text>
        <v-card-actions>
          <v-btn text class="text-none" @click="removeSaved">Delete</v-btn>
          <v-spacer />
          <v-btn text class="text-none" @click="downloadSaved">
            Download
          </v-btn>
          <v-btn text class="text-none" @click="shown = ''">Close</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script src="./Mythos.js" />

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
}

/* The bar at the top */
.bar {
  display: flex;
  align-items: center;
  gap: 4px;
  height: 52px;
  padding: 0 12px;
}
.logo {
  width: 118px;
  margin-right: 8px;
}
.menu-button,
.run {
  letter-spacing: normal;
  text-transform: none;
}
.menu-button {
  padding: 0 10px !important;
  min-width: 0 !important;
}
.only-narrow {
  display: none;
}
.run {
  width: 84px;
  margin-left: 4px;
  font-weight: bold;
}
.shortcut {
  margin-left: 24px;
  color: #b0b0b0;
  font-size: 0.8125rem;
}

/* The editor and the results next to it */
.panes {
  flex: 1;
}
main.panes {
  border-top: 1px solid #3c3c3c;
}
.pane {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}
.pane-bar {
  display: flex;
  align-items: center;
  flex: 0 0 40px;
  min-width: 0;
  font-size: 0.875rem;
}
.pane-tabs {
  flex: 1;
  min-width: 0;
}
.pane-tabs .v-tab {
  min-width: 0;
  padding: 0 14px;
  letter-spacing: normal;
  text-transform: none;
}
.pane-body {
  flex: 1;
  min-height: 0;
  border-top: 1px solid #3c3c3c;
}
.bar-icon {
  flex: none;
  width: 40px;
  height: 100%;
}
.bar-icon:hover {
  background: #2c2c2c;
}
/* A small picture of where the results go */
.dock-icon {
  display: block;
  width: 16px;
  height: 14px;
  margin: auto;
  border: 1.5px solid #b0b0b0;
  border-right-width: 6px;
  border-radius: 2px;
}
.dock-icon.bottom {
  border-right-width: 1.5px;
  border-bottom-width: 6px;
}
.position {
  flex: none;
  color: #b0b0b0;
  font-size: 0.8125rem;
}
.count {
  min-width: 20px;
  margin-left: 8px;
  padding: 0 6px;
  border-radius: 10px;
  color: #1e1e1e;
  font-size: 0.75rem;
  line-height: 20px;
}
.count-error {
  background: #ff8a80;
}
.count-warning {
  background: #ffd54f;
}

/* What the tabs show */
.scroll {
  height: 100%;
  overflow: auto;
}
.saved-text {
  max-height: 50vh;
  overflow: auto;
  color: #ccc;
  font-family: "Fira Mono", monospace;
  font-size: 0.8125rem;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.empty {
  padding: 14px 16px;
  color: #b0b0b0;
  font-size: 0.875rem;
}
.code {
  font-family: "Fira Mono", monospace;
  font-size: 0.8125rem;
}
.problem {
  display: flex;
  align-items: baseline;
  gap: 12px;
  width: 100%;
  padding: 10px 16px;
  border-bottom: 1px solid #333;
  font-size: 0.875rem;
  text-align: left;
}
.problem-text {
  flex: 1;
}
.problem:hover,
.tokens tbody tr:hover {
  background: #2c2c2c;
}
.tokens {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.8125rem;
}
.tokens th {
  position: sticky;
  top: 0;
  background: #252525;
  color: #b0b0b0;
  font-weight: 500;
}
.tokens th,
.tokens td {
  padding: 6px 16px;
  text-align: left;
}
.tokens tbody tr {
  cursor: pointer;
}

@media (max-width: 480px) {
  .bar {
    gap: 0;
    padding: 0 8px;
  }
  /* Only the pillar, there is no room for the name */
  .logo {
    width: 18px;
    height: 22px;
    margin-right: 4px;
    object-fit: cover;
    object-position: left;
  }
  .menu-button {
    padding: 0 8px !important;
  }
  .run {
    width: 76px;
  }
  .only-narrow {
    display: inline-flex;
  }
  .only-wide {
    display: none;
  }
  .pane-bar .position {
    display: none;
  }
}
</style>
