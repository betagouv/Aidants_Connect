import {BaseController, aidantsConnectApplicationReady} from "AidantsConnectApplication"
import "autoComplete"

class LieuFormController extends BaseController {
    static targets = [
        "adresseFields",
        "siretInput",
        "siretButton",
        "siretError",
        "adresseInput",
        "lieuExistant",
        "lieuExistantNom",
        "lieuExistantInfos",
        "lieuExistantBouton",
    ]
    static values = {
        siretUrl: String,
        apiBaseUrl: String,
    }

    connect() {
        this.abortController = new AbortController()
        const checkbox = this.element.querySelector('input[name="est_itinerant"]')
        if (checkbox) {
            this.toggleAdresse({target: checkbox})
        }
        if (this.apiBaseUrlValue && this.hasAdresseInputTarget) {
            this.initAdresseAutocomplete()
        }
        this.initTypologieAutocomplete()
        const duplicatesAlert = this.element.querySelector("#duplicates-alert")
        if (duplicatesAlert) {
            duplicatesAlert.scrollIntoView({behavior: "smooth", block: "start"})
        }
    }

    disconnect() {
        if (this.abortController) {
            this.abortController.abort()
        }
    }

    toggleAdresse(event) {
        const itinerant = event.target.checked
        this.adresseFieldsTargets.forEach((container) => {
            container.querySelectorAll("input, textarea").forEach((input) => {
                input.disabled = itinerant
            })
            container.style.opacity = itinerant ? "0.5" : ""
        })
    }

    async lookupSiret() {
        const siret = this.siretInputTarget.value.replace(/ /g, "")
        this.hideSiretError()
        if (!/^\d{14}$/.test(siret)) {
            this.showSiretError("Le numéro de SIRET doit comporter 14 chiffres.")
            return
        }
        this.siretButtonTarget.disabled = true
        try {
            const url = new URL(this.siretUrlValue, window.location.origin)
            url.searchParams.append("siret", siret)
            const response = await fetch(url.toString(), {headers: {"Accept": "application/json"}})
            const data = await response.json()
            if (!response.ok) {
                this.showSiretError(data.error || "Erreur lors de la recherche.")
                return
            }
            // Successful search: the (cleaned) SIRET is entered into the field
            this.siretInputTarget.value = siret
            const nomInput = this.element.querySelector('input[name="nom"]')
            const adresseInput = this.element.querySelector('textarea[name="adresse"]')
            if (data.nom && nomInput && !nomInput.value) {
                nomInput.value = data.nom
            }
            if (data.adresse && adresseInput) {
                adresseInput.value = data.adresse
            }
            this.renderLieuExistant(data.lieu_existant)
        } catch (e) {
            this.showSiretError("Erreur lors de la recherche du SIRET.")
        } finally {
            this.siretButtonTarget.disabled = false
        }
    }

    renderLieuExistant(lieu) {
        if (!this.hasLieuExistantTarget) {
            return
        }
        if (!lieu) {
            this.lieuExistantTarget.hidden = true
            return
        }
        const pluriel = lieu.aidants_count > 1 ? "s" : ""
        this.lieuExistantNomTarget.textContent = lieu.nom
        this.lieuExistantInfosTarget.textContent =
            `${lieu.typologie} · ${lieu.adresse} · ` +
            `${lieu.aidants_count} personne${pluriel} rattachée${pluriel}`
        this.lieuExistantBoutonTarget.value = lieu.id
        this.lieuExistantTarget.hidden = false
    }

    showSiretError(message) {
        if (this.hasSiretErrorTarget) {
            this.siretErrorTarget.textContent = message
            this.siretErrorTarget.hidden = false
        }
    }

    hideSiretError() {
        if (this.hasSiretErrorTarget) {
            this.siretErrorTarget.hidden = true
        }
    }

    initAdresseAutocomplete() {
        const input = this.adresseInputTarget
        this.autocompleteWidget = new window.autoComplete({
            // The library derives the wrapper/list classes from `name`
            // (e.g. "autocomplete-input_wrapper"); autocomplete.css styles
            // that class, so keep it in sync with the stylesheet.
            name: "autocomplete-input",
            selector: () => input,
            data: {
                src: async (query) => this.searchAdresses(query),
                cache: false,
            },
            threshold: 7,
            searchEngine: (_, record) => record,
            resultsList: {noResults: true},
            resultItem: {highlight: true, selected: "autoComplete_selected"},
            events: {
                input: {
                    selection: (event) => {
                        input.value = event.detail.selection.value
                    },
                },
            },
        })
    }

    async searchAdresses(query) {
        const url = new URL(this.apiBaseUrlValue)
        url.searchParams.append("q", query)
        url.searchParams.append("limit", "5")
        try {
            const response = await fetch(url.toString(), {headers: {"Accept": "application/json"}})
            const json = await response.json()
            return (json.features || []).map((feature) => feature.properties.label)
        } catch (e) {
            return []
        }
    }

    initTypologieAutocomplete() {
        const select = this.element.querySelector('select[name="typologie"]')
        if (!select) {
            return
        }
        const normalize = (text) =>
            text
                .normalize("NFD")
                .replace(/[\u0300-\u036f]/g, "")
                .toLowerCase()

        const options = Array.from(select.options).filter(
            (option) => option.value !== ""
        )

        // Visible text field enhancing the native select, which stays
        // submitted with the form and acts as a fallback without JavaScript.
        const input = document.createElement("input")
        input.type = "text"
        input.id = `${select.id}-autocomplete`
        input.className = "fr-input"
        input.setAttribute("autocomplete", "off")
        if (select.required) {
            input.setAttribute("aria-required", "true")
        }
        const emptyOption = Array.from(select.options).find(
            (option) => option.value === ""
        )
        if (emptyOption) {
            input.placeholder = emptyOption.text
        }

        // The existing label now targets the text field
        const label = this.element.querySelector(`label[for="${select.id}"]`)
        if (label) {
            label.htmlFor = input.id
        }

        select.before(input)
        select.hidden = true
        select.removeAttribute("required")

        const selectedLabel = () => {
            const current = options.find(
                (option) => option.value === select.value
            )
            return current ? current.text : ""
        }

        // Same `name` as the address autocomplete: the generated classes
        // (autocomplete-input_wrapper…) are styled by autocomplete.css.
        this.typologieAutocompleteWidget = new window.autoComplete({
            name: "autocomplete-input",
            selector: () => input,
            data: {
                src: options.map((option) => option.text),
                cache: true,
            },
            threshold: 1,
            // The library renders the search engine's return value:
            // return the record on match (like the address autocomplete),
            // false otherwise.
            searchEngine: (query, record) =>
                normalize(record).includes(normalize(query)) ? record : false,
            resultsList: {noResults: true},
            resultItem: {highlight: true, selected: "autoComplete_selected"},
            events: {
                input: {
                    selection: (event) => {
                        const choice = event.detail.selection.value
                        input.value = choice
                        const option = options.find((o) => o.text === choice)
                        if (option) {
                            select.value = option.value
                            select.dispatchEvent(
                                new Event("change", {bubbles: true})
                            )
                        }
                    },
                },
            },
        })

        // Keep the displayed text consistent with the select value:
        // when leaving the field, revert to the selected option's label.
        input.addEventListener(
            "blur",
            () => {
                input.value = selectedLabel()
            },
            {signal: this.abortController.signal}
        )

        input.value = selectedLabel()
    }
}

aidantsConnectApplicationReady.then((application) => application.register("lieu-form", LieuFormController))
