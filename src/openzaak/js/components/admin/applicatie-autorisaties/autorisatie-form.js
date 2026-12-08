// SPDX-License-Identifier: EUPL-1.2
// Copyright (C) 2019 - 2020 Dimpact
import React, { useState, useContext } from "react";
import PropTypes from "prop-types";

import { COMPONENT_CHOICES } from '../../../forms/constants';
import { CheckboxSelect } from './checkbox-select';
import { RadioSelect } from './radio-select';

import { ConstantsContext, PrefixContext } from './context';

import { TypesSelection, VertrouwelijkheidAanduiding } from './extra-attributes';

const VA_COMPONENTS = [
    'zrc',
    'drc'
];

const COMPONENT_TO_TYPES = {
    // component: [verboseNamePlural, fieldOnSerializer]
    zrc: ['ZAAKTYPEN', 'zaaktypen'],
    drc: ['INFORMATIEOBJECTTYPEN', 'informatieobjecttypen'],
    brc: ['BESLUITTTYPEN', 'besluittypen'],
};

const getAvailableScopeChoices = (component, componentPrefixes, scopeChoices) => {
    const prefixes = componentPrefixes[component] || [];
    return scopeChoices.filter(([scope]) =>
        prefixes.some(prefix => scope.startsWith(`${prefix}.`))
    );
};


const TypeSelector = ({ typeInfo, values = {}, errors = {} }) => {
    const [ verboseNamePlural, typeOptionsField ] = typeInfo;

    return (
        <React.Fragment>
            <h4 className="autorisatie-form__extra-title">Voor welke typen geldt dit?</h4>
            <TypesSelection
                verboseNamePlural={verboseNamePlural}
                typeOptionsField={typeOptionsField}
                initialValue={values.related_type_selection}
                selectedValues={values[typeOptionsField]}
                externalValues={values.externe_typen}
                selectedCatalogi={values.catalogi}
                errors={errors[typeOptionsField]}
                errorsExternal={errors.externe_typen}
            />
        </React.Fragment>
    );
};

TypeSelector.propTypes = {
    typeInfo: PropTypes.array.isRequired,
    values: PropTypes.object,
    errors: PropTypes.object,
};

const FORM_DEFAULT_DATA = {
    errors: {},
    values: {
        scopes: [],
    },
};

const AutorisatieForm = ({ index, data = FORM_DEFAULT_DATA }) => {
    const initialComponent = data.values.component || '';
    const [{ selectedComponent, activatedComponents }, setComponent] = useState({
        selectedComponent: initialComponent,
        activatedComponents: initialComponent ? [initialComponent] : [],
    });
    const [scopesByComponent, setScopesByComponent] = useState(() => ({
        [initialComponent]: data.values.scopes || [],
    }));

    const { scopeChoices, componentPrefixes } = useContext(ConstantsContext);
    const availableScopeChoices = getAvailableScopeChoices(
        selectedComponent, componentPrefixes, scopeChoices
    );

    const isEven = (index % 2) === 0;
    return (
        <PrefixContext.Provider value={`form-${index}`}>

            <div className={`autorisatie-form autorisatie-form--${isEven ? 'even' : 'odd'}`}>
                <div className="autorisatie-form__component">
                    <h3 className="autorisatie-form__field-title">Component</h3>
                    <RadioSelect
                        choices={COMPONENT_CHOICES}
                        name="component"
                        initialValue={initialComponent}
                        errors={data.errors.component}
                        onChange={(component) => setComponent((previous) => ({
                            selectedComponent: component,
                            activatedComponents: previous.activatedComponents.includes(component)
                                ? previous.activatedComponents
                                : [...previous.activatedComponents, component],
                        }))}
                    />
                </div>

                <div key={`scopes-${selectedComponent}`} className="autorisatie-form__scopes">
                    <h3 className="autorisatie-form__field-title">Selecteer scopes</h3>
                    {
                        availableScopeChoices.length ?
                            (<CheckboxSelect
                                choices={availableScopeChoices}
                                name="scopes"
                                initialValue={scopesByComponent[selectedComponent] || []}
                                onChange={(scopes) => setScopesByComponent((previous) => ({
                                    ...previous,
                                    [selectedComponent]: scopes,
                                }))}
                                errors={selectedComponent === initialComponent ? data.errors.scopes : undefined}
                            />) :
                            <span className="autorisatie-form__select-component">(kies eerst een component)</span>
                    }
                </div>

                <div className="autorisatie-form__extra-container">
                    <h3 className="autorisatie-form__field-title">Extra parameters</h3>
                    {!COMPONENT_TO_TYPES[selectedComponent] &&
                        <span className="autorisatie-form__select-component">(er zijn geen relevante extra opties)</span>
                    }
                    {activatedComponents.map((component) => {
                        const typeInfo = COMPONENT_TO_TYPES[component];
                        if (!typeInfo) return null;

                        const active = component === selectedComponent;
                        const { values, errors } = component === initialComponent
                            ? data
                            : FORM_DEFAULT_DATA;
                        const prefix = active ? `form-${index}` : `form-${index}-${component}`;

                        return (
                            <fieldset
                                key={component}
                                hidden={!active}
                                disabled={!active}
                                className={active ? "autorisatie-form__extra" : undefined}
                            >
                                <PrefixContext.Provider value={prefix}>
                                    <div className="autorisatie-form__types-selection">
                                        <TypeSelector typeInfo={typeInfo} values={values} errors={errors} />
                                    </div>
                                    {VA_COMPONENTS.includes(component) &&
                                        <div>
                                            <VertrouwelijkheidAanduiding
                                                initialValue={values.vertrouwelijkheidaanduiding}
                                                errors={errors.vertrouwelijkheidaanduiding}
                                            />
                                        </div>
                                    }
                                </PrefixContext.Provider>
                            </fieldset>
                        );
                    })}
                </div>

            </div>

        </PrefixContext.Provider>
    );
};

AutorisatieForm.propTypes = {
    index: PropTypes.number.isRequired,
    data: PropTypes.shape({
        errors: PropTypes.object.isRequired,
        values: PropTypes.object.isRequired,
    }),
};

export { AutorisatieForm };
