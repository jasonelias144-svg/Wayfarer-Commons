import catalog from "./catalog.json" with {type:"json"};
export {catalog};

export function familyOf(group) {
  if (!Object.hasOwn(catalog.families,group)) throw Error("Unknown template family.");
  return catalog.families[group];
}

export function selection(group, choice, target) {
  const family=familyOf(group);
  choice=choice===undefined?family.defaultChoice:choice;
  target=target===undefined?family.defaultTarget:target;
  if (!Number.isInteger(choice)||choice<1||choice>13||!Number.isInteger(target)||target<1||target>12)
    throw Error("Choose a slot from 1–13 and a multichannel target from 1–12.");
  const slot=choice===13?target:choice;
  return {group,choice,target,slot,template:structuredClone(family.templates[slot-1])};
}
export function preference(state,group) {
  const saved=state.templatePreferences?.[group];
  return selection(group,saved?.choice,saved?.target);
}
